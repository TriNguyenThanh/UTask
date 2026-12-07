"""Discover Python services and derive CI/release matrices from source and Compose."""

from __future__ import annotations

import argparse
import json
import os
import re
import tomllib
from pathlib import Path

import yaml


def load_compose_services(compose_path: Path) -> dict:
    """Load Compose services, recursively resolving top-level `include:` entries."""
    document = yaml.safe_load(compose_path.read_text(encoding="utf-8")) or {}
    merged: dict = {}
    for entry in document.get("include") or []:
        paths = (
            entry["path"]
            if isinstance(entry, dict)
            else entry
        )
        if isinstance(paths, str):
            paths = [paths]
        for rel in paths:
            included = (compose_path.parent / rel).resolve()
            merged.update(load_compose_services(included))
    merged.update(document.get("services") or {})
    return merged


def read_python_services(root: Path, compose: dict):
    """Read runnable app manifests, without loading any service dependencies."""
    services = {}
    required = ("pyproject.toml", "uv.lock", "Dockerfile")
    for directory in sorted((root / "apps").iterdir()):
        if not directory.is_dir() or directory.name == "web":
            continue
        present = [
            filename for filename in required if (directory / filename).is_file()
        ]
        if not present:
            continue  # README-only scaffolding has no runnable service.
        missing = sorted(set(required) - set(present))
        if missing:
            raise ValueError(f"{directory.name} is missing {', '.join(missing)}")
        if not re.fullmatch(r"[a-z][a-z0-9-]*-service", directory.name):
            raise ValueError(f"Invalid service directory: {directory.name}")
        if directory.name not in compose:
            raise ValueError(f"{directory.name} has no staging Compose service")
        runtime = compose[directory.name]
        if runtime.get("profiles", []) not in ([], [directory.name]):
            raise ValueError(f"{directory.name} requires its own Compose profile")
        project = tomllib.loads(
            (directory / "pyproject.toml").read_text(encoding="utf-8")
        )
        services[directory.name] = {
            "runtime": runtime,
            "django": any(
                re.match(r"django(?:[\[<>=!~; ]|$)", dependency, re.IGNORECASE)
                for dependency in project.get("project", {}).get("dependencies", [])
            ),
            "settings": project.get("tool", {})
            .get("pytest", {})
            .get("ini_options", {})
            .get("DJANGO_SETTINGS_MODULE", ""),
        }
    if not services:
        raise ValueError("No runnable Python services found")
    return services


def _validate_service_role(
    name, runtime, compose, services, infrastructure_services, gateways
):
    role = runtime.get("x-deploy", {}).get("role")
    if role != "migration" or name in services:
        _require_healthcheck(name, runtime)
    if name in services:
        return
    if role == "infrastructure":
        infrastructure_services.append(name)
    elif role == "gateway":
        gateways.append(name)
    elif role in ("worker", "migration"):
        application = runtime["x-deploy"].get("application")
        if application not in services or runtime.get("image") != compose[application].get(
            "image"
        ):
            raise ValueError(
                f"{name}: {role} must use the image of a discovered application"
            )
    else:
        raise ValueError(
            f"{name}: declare x-deploy.role (infrastructure, gateway, worker or migration)"
        )


def _require_healthcheck(name, runtime):
    healthcheck = runtime.get("healthcheck", {})
    test = healthcheck.get("test") if isinstance(healthcheck, dict) else None
    enabled = isinstance(test, str) and bool(test.strip())
    if isinstance(test, list):
        enabled = (
            len(test) > 1
            and test[0] in ("CMD", "CMD-SHELL")
            and all(isinstance(argument, str) for argument in test)
            and bool(test[1].strip())
        )
    if not isinstance(healthcheck, dict) or not enabled or healthcheck.get("disable"):
        raise ValueError(f"{name} requires an enabled Compose healthcheck")


def validate_runtime(compose: dict, services: dict):
    """Validate active Compose dependencies and declared runtime responsibilities."""

    def dependencies(name, visiting=()):
        if name in visiting:
            raise ValueError(f"Dependency cycle involving {name}")
        if name not in compose:
            raise ValueError(f"Missing Compose dependency: {name}")
        result = set()
        for dependency, options in compose[name].get("depends_on", {}).items():
            if (
                isinstance(options, dict)
                and options.get("required") is False
                and dependency not in active
            ):
                continue
            if dependency.endswith("-service") and dependency not in services:
                raise ValueError(f"{name} requires unimplemented service {dependency}")
            result.add(dependency)
            result.update(dependencies(dependency, (*visiting, name)))
        return result

    active = {
        name
        for name, runtime in compose.items()
        if not runtime.get("profiles")
        or set(runtime["profiles"]).intersection(services)
    }
    for name in tuple(active):
        active.update(dependencies(name))
    # Keep optional infrastructure as deploy candidates. The server filters this
    # list against its actual Compose profiles before starting any container.
    optional_infrastructure = {
        dependency
        for name in active
        for dependency, options in compose[name].get("depends_on", {}).items()
        if isinstance(options, dict)
        and options.get("required") is False
        and compose.get(dependency, {}).get("x-deploy", {}).get("role")
        == "infrastructure"
    }
    infrastructure_services = []
    gateways = []
    for name in sorted(active | optional_infrastructure):
        if not re.fullmatch(r"[a-z][a-z0-9-]*", name):
            raise ValueError(f"Invalid Compose service name: {name}")
        _validate_service_role(
            name, compose[name], compose, services, infrastructure_services, gateways
        )
    if len(gateways) != 1:
        raise ValueError("Staging requires exactly one active gateway")
    return (
        infrastructure_services,
        gateways[0],
        {name: dependencies(name) for name in services},
    )


def _collect_gateway_health_paths(name, post_deploy, existing):
    if not isinstance(post_deploy, dict) or (
        "gateway_health_path" not in post_deploy
        and "gateway_health_paths" not in post_deploy
    ):
        raise ValueError(
            f"{name}: declare x-deploy.gateway_health_path (null for internal services)"
        )
    if "gateway_health_paths" in post_deploy:
        raw_paths = post_deploy["gateway_health_paths"]
        if not isinstance(raw_paths, list) or not raw_paths:
            raise ValueError(
                f"{name}: gateway_health_paths must be a non-empty list of absolute HTTP paths"
            )
    else:
        health_path = post_deploy["gateway_health_path"]
        raw_paths = [] if health_path is None else [health_path]
    for health_path in raw_paths:
        if (
            not isinstance(health_path, str)
            or not re.fullmatch(r"/[A-Za-z0-9._/-]+", health_path)
            or health_path.startswith("//")
        ):
            raise ValueError(
                f"{name}: gateway_health_path must be an absolute HTTP path"
            )
        if health_path in existing:
            raise ValueError(f"Duplicate gateway_health_path: {health_path}")
        existing.append(health_path)


def _build_service_test_env(name, service, compose, deps):
    needs_postgres = any(
        compose[dependency].get("image", "").split(":")[0] == "postgres"
        for dependency in deps
    )
    test_env = {}
    if needs_postgres:
        test_env.update(
            POSTGRES_HOST="127.0.0.1",
            POSTGRES_PORT="5432",
            POSTGRES_USER="utask_ci",
            POSTGRES_PASSWORD="ci-only-postgres-password",
            DATABASE_NAME="ci",
        )
    if "redis" in deps:
        test_env["REDIS_URL"] = "redis://127.0.0.1:6379/15"
    overrides = service["runtime"].get("x-ci", {}).get("test_env", {})
    if not isinstance(overrides, dict) or any(
        not isinstance(value, str) for value in overrides.values()
    ):
        raise ValueError(f"{name}: x-ci.test_env must contain string values")
    test_env.update(overrides)
    if service["django"]:
        if not service["settings"]:
            raise ValueError(f"{name}: declare DJANGO_SETTINGS_MODULE in pytest settings")
        test_env.setdefault("DJANGO_SETTINGS_MODULE", service["settings"])
    return test_env, needs_postgres


def discover_services(root: Path, changed_files=(), *, shared=False, deployment=False):
    compose = load_compose_services(root / "docker-compose.staging.yml")
    services = read_python_services(root, compose)
    infrastructure_services, gateway, dependencies = validate_runtime(compose, services)

    checks, release_services, django_services, gateway_health_paths = [], [], [], []
    release_needed = False
    for name, service in services.items():
        runtime = service["runtime"]
        _collect_gateway_health_paths(
            name, runtime.get("x-deploy", {}), gateway_health_paths
        )
        deps = dependencies[name]
        test_env, needs_postgres = _build_service_test_env(name, service, compose, deps)
        service_files = [
            Path(path).relative_to(f"apps/{name}")
            for path in changed_files
            if path.startswith(f"apps/{name}/")
        ]
        code_changed = any(
            "tests" not in path.parts
            and path.name not in {"conftest.py", "tests.py"}
            and not path.name.startswith("test_")
            and not path.name.endswith("_test.py")
            for path in service_files
        )
        changed = code_changed or deployment
        release_needed = release_needed or changed
        if shared or service_files or deployment:
            checks.append(
                {
                    "service": name,
                    "postgres": needs_postgres,
                    "redis": "redis" in deps,
                    "test_env": json.dumps(test_env),
                    "django": service["django"],
                }
            )
        release_services.append({"service": name})
        if service["django"]:
            django_services.append(name)
    web = root / "apps/web"
    if web.exists() and not all(
        (web / filename).is_file() for filename in ("package.json", "pnpm-lock.yaml")
    ):
        raise ValueError("Web exists but is missing its package manifest or lockfile")
    return {
        "services": list(services),
        "checks": {"include": checks},
        "checks_needed": bool(checks),
        "release_matrix": {"include": release_services},
        "release_needed": release_needed,
        "django_services": django_services,
        "gateway_health_paths": gateway_health_paths,
        "infrastructure_services": infrastructure_services,
        "gateway_service": gateway,
        "web_ready": web.exists(),
    }


def write_test_environment(root: Path, service: str, output: Path):
    """Hydrate one service's test environment on its own GitHub runner."""
    if not re.fullmatch(r"[a-z][a-z0-9-]*-service", service):
        raise ValueError("Invalid Python service name")
    result = discover_services(root, shared=True)
    check = next(
        (check for check in result["checks"]["include"] if check["service"] == service),
        None,
    )
    if check is None:
        raise ValueError(f"Unknown Python service: {service}")
    environment = json.loads(check["test_env"])
    for name, value in environment.items():
        if (
            not re.fullmatch(r"[A-Z_][A-Z0-9_]*", name)
            or name.startswith(("GITHUB_", "RUNNER_"))
            or name == "NODE_OPTIONS"
        ):
            raise ValueError("Invalid or reserved test environment variable name")
        if any(character in value for character in ("\n", "\r", "\0")):
            raise ValueError("Test environment values must be single-line without NUL")
    with output.open("a", encoding="utf-8", newline="\n") as file:
        file.writelines(f"{name}={value}\n" for name, value in environment.items())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write-test-env", metavar="SERVICE")
    arguments = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    if arguments.write_test_env:
        output = os.environ.get("GITHUB_ENV")
        if not output:
            parser.error("--write-test-env requires GITHUB_ENV")
        write_test_environment(root, arguments.write_test_env, Path(output))
        return
    result = discover_services(
        root,
        json.loads(os.environ.get("CHANGED_FILES", "[]")),
        shared=os.environ.get("SHARED_CHANGED") == "true",
        deployment=os.environ.get("DEPLOYMENT_CHANGED") == "true",
    )
    output = os.environ.get("GITHUB_OUTPUT")
    if output:
        # Runner job outputs may be dropped wholesale when a matrix includes
        # credential-shaped test values. Only transport scheduling metadata.
        result["checks"] = {
            "include": [
                {key: check[key] for key in ("service", "postgres", "redis", "django")}
                for check in result["checks"]["include"]
            ]
        }
        with open(output, "a") as file:
            file.writelines(
                f"{name}={json.dumps(value)}\n" for name, value in result.items()
            )
    print(json.dumps(result))


if __name__ == "__main__":
    main()
