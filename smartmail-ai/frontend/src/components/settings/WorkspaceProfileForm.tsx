import { useEffect, useState, type FormEvent } from "react";

import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { getMyWorkspace, updateMyWorkspace } from "@/services/settings.service";

export function WorkspaceProfileForm() {
  const [isLoading, setIsLoading] = useState(true);
  const [isSaving, setIsSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  const [workspaceName, setWorkspaceName] = useState("");
  const [companyName, setCompanyName] = useState("");
  const [industry, setIndustry] = useState("");
  const [website, setWebsite] = useState("");
  const [businessPhone, setBusinessPhone] = useState("");
  const [businessAddress, setBusinessAddress] = useState("");
  const [country, setCountry] = useState("");
  const [timezone, setTimezone] = useState("UTC");

  useEffect(() => {
    let active = true;
    getMyWorkspace()
      .then((ws) => {
        if (!active) return;
        setWorkspaceName(ws.workspace_name);
        setCompanyName(ws.company_name ?? "");
        setIndustry(ws.industry ?? "");
        setWebsite(ws.website ?? "");
        setBusinessPhone(ws.business_phone ?? "");
        setBusinessAddress(ws.business_address ?? "");
        setCountry(ws.country ?? "");
        setTimezone(ws.timezone || "UTC");
      })
      .catch((err) => {
        if (active) {
          setError(
            err instanceof Error
              ? err.message
              : "Unable to load workspace profile."
          );
        }
      })
      .finally(() => {
        if (active) setIsLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setSuccess(null);

    if (workspaceName.trim().length < 2) {
      setError("Workspace name must be at least 2 characters.");
      return;
    }

    setIsSaving(true);
    try {
      await updateMyWorkspace({
        workspace_name: workspaceName.trim(),
        company_name: companyName.trim() || null,
        industry: industry.trim() || null,
        website: website.trim() || null,
        business_phone: businessPhone.trim() || null,
        business_address: businessAddress.trim() || null,
        country: country.trim() || null,
        timezone: timezone.trim() || "UTC",
      });
      setSuccess("Workspace profile updated.");
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Unable to update workspace profile."
      );
    } finally {
      setIsSaving(false);
    }
  };

  if (isLoading) {
    return (
      <div className="h-56 animate-pulse border border-white/10 bg-[#0F0F11]" />
    );
  }

  return (
    <section className="border border-white/10 bg-[#0F0F11] p-6 space-y-5">
      <div className="border-b border-white/10 pb-4">
        <h2 className="text-base font-normal text-white">
          Workspace & Company Profile
        </h2>
        <p className="mt-1 text-xs font-light text-[#71717A]">
          Optional business metadata scoped strictly to your isolated
          workspace.
        </p>
      </div>

      {error && <Alert variant="error">{error}</Alert>}
      {success && <Alert variant="success">{success}</Alert>}

      <form
        onSubmit={handleSubmit}
        className="grid grid-cols-1 gap-4 md:grid-cols-2"
        noValidate
      >
        <div className="space-y-2">
          <Label htmlFor="ws-name">Workspace Name</Label>
          <Input
            id="ws-name"
            value={workspaceName}
            onChange={(e) => setWorkspaceName(e.target.value)}
            required
          />
        </div>
        <div className="space-y-2">
          <Label htmlFor="ws-company">Company Name (Optional)</Label>
          <Input
            id="ws-company"
            value={companyName}
            onChange={(e) => setCompanyName(e.target.value)}
          />
        </div>
        <div className="space-y-2">
          <Label htmlFor="ws-industry">Industry (Optional)</Label>
          <Input
            id="ws-industry"
            value={industry}
            onChange={(e) => setIndustry(e.target.value)}
            placeholder="SaaS, Consulting, Marketing..."
          />
        </div>
        <div className="space-y-2">
          <Label htmlFor="ws-website">Website (Optional)</Label>
          <Input
            id="ws-website"
            value={website}
            onChange={(e) => setWebsite(e.target.value)}
            placeholder="https://example.com"
          />
        </div>
        <div className="space-y-2">
          <Label htmlFor="ws-phone">Business Phone (Optional)</Label>
          <Input
            id="ws-phone"
            value={businessPhone}
            onChange={(e) => setBusinessPhone(e.target.value)}
          />
        </div>
        <div className="space-y-2">
          <Label htmlFor="ws-country">Country (Optional)</Label>
          <Input
            id="ws-country"
            value={country}
            onChange={(e) => setCountry(e.target.value)}
          />
        </div>
        <div className="space-y-2">
          <Label htmlFor="ws-address">Business Address (Optional)</Label>
          <Input
            id="ws-address"
            value={businessAddress}
            onChange={(e) => setBusinessAddress(e.target.value)}
          />
        </div>
        <div className="space-y-2">
          <Label htmlFor="ws-timezone">Workspace Timezone</Label>
          <Input
            id="ws-timezone"
            value={timezone}
            onChange={(e) => setTimezone(e.target.value)}
          />
        </div>

        <div className="md:col-span-2 flex justify-end pt-2">
          <Button type="submit" variant="primary" disabled={isSaving}>
            {isSaving ? "Saving..." : "Save Workspace Profile"}
          </Button>
        </div>
      </form>
    </section>
  );
}
