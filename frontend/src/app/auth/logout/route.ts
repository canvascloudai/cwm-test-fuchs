import * as oidc from "openid-client";
import { NextResponse, type NextRequest } from "next/server";
import { config } from "@/lib/server/config";
import { isSameOrigin } from "@/lib/server/http";
import { oidcConfig } from "@/lib/server/oidc";
import { destroySession, getSession } from "@/lib/server/session";
import { safeEqual } from "@/lib/server/crypto";

// POST only (with CSRF token) so third-party pages cannot log users out.
export async function POST(request: NextRequest) {
  const current = await getSession();
  const form = await request.formData();
  const csrf = String(form.get("csrf") ?? "");
  if (!current || !isSameOrigin(request, config().APP_URL) || !safeEqual(csrf, current.session.csrfToken)) {
    return NextResponse.redirect(new URL("/", config().APP_URL), 303);
  }
  const session = await destroySession();
  const endSession = oidc.buildEndSessionUrl(await oidcConfig(), {
    post_logout_redirect_uri: new URL("/", config().APP_URL).toString(),
    ...(session?.idToken ? { id_token_hint: session.idToken } : {}),
  });
  return NextResponse.redirect(endSession, 303);
}
