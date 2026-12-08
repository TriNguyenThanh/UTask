import { describe, expect, it } from "vitest";

import { toGitHubIntegrationState } from "@/features/notifications/lib/githubAccount";
import { buildLinkedAccount } from "@/test/integrationHandlers";

describe("toGitHubIntegrationState", () => {
  it("treats a linked account as connected only while its authorization is active", () => {
    expect(toGitHubIntegrationState(buildLinkedAccount({ authorization_status: "ACTIVE" })).status).toBe("connected");
  });

  it.each(["REAUTH_REQUIRED", "REVOKED", "NOT_AUTHORIZED"] as const)("offers reconnecting when authorization is %s", (authorization) => {
    expect(toGitHubIntegrationState(buildLinkedAccount({ authorization_status: authorization })).status).toBe("token-expired");
  });
});
