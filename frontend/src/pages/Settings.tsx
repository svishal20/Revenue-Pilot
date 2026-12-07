import { Card } from "../components/ui/Card";

export function SettingsPage() {
  return (
    <div>
      <h1 className="text-xl font-semibold text-ink">Settings</h1>
      <p className="mt-1 text-sm text-ink-muted">
        Merchant account settings, real authentication, and API key management arrive with a later
        phase — there is no settings API yet, so nothing here is faked.
      </p>
      <Card className="mt-6 max-w-lg">
        <p className="text-sm font-medium text-ink">Aarambh Lifestyle</p>
        <p className="mt-1 text-sm text-ink-muted">
          Demo identity — every request is currently authenticated as this one fixed merchant (see
          backend/app/core/demo_auth.py). Real login/logout is not implemented yet.
        </p>
      </Card>
    </div>
  );
}
