import { useState } from "react";
import { Sparkles, X } from "lucide-react";

import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { generateAICampaignTemplate } from "@/services/campaign.service";

interface CampaignAIGeneratorModalProps {
  open: boolean;
  availablePlaceholders: string[];
  onClose: () => void;
  onApplyTemplate: (subject: string, body: string) => void;
}

export function CampaignAIGeneratorModal({
  open,
  availablePlaceholders,
  onClose,
  onApplyTemplate,
}: CampaignAIGeneratorModalProps) {
  const [purpose, setPurpose] = useState("");
  const [audience, setAudience] = useState("");
  const [product, setProduct] = useState("");
  const [keyPoints, setKeyPoints] = useState("");
  const [tone, setTone] = useState("professional");
  const [language, setLanguage] = useState("English");
  const [cta, setCta] = useState("");
  const [isGenerating, setIsGenerating] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [alternatives, setAlternatives] = useState<string[]>([]);
  const [draftSubject, setDraftSubject] = useState("");
  const [draftBody, setDraftBody] = useState("");

  if (!open) return null;

  const handleGenerate = async () => {
    setError(null);
    setIsGenerating(true);
    try {
      const res = await generateAICampaignTemplate({
        campaign_purpose: purpose,
        target_audience: audience,
        product_or_service: product,
        key_points: keyPoints
          .split("\n")
          .map((s) => s.trim())
          .filter(Boolean),
        tone,
        language,
        call_to_action: cta,
        available_placeholders: availablePlaceholders,
      });
      setDraftSubject(res.data.subject);
      setDraftBody(res.data.body);
      setAlternatives(res.data.alternative_subjects);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "AI template generation failed. Verify Gemini configuration."
      );
    } finally {
      setIsGenerating(false);
    }
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="Generate Campaign Email with AI"
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 p-4"
    >
      <div className="max-h-[90vh] w-full max-w-2xl overflow-y-auto border border-white/15 bg-[#0F0F11] p-6 space-y-4">
        <div className="flex items-center justify-between border-b border-white/10 pb-3">
          <div className="flex items-center gap-2">
            <Sparkles className="h-4 w-4 text-[#6366F1]" />
            <h2 className="text-base font-normal text-white">
              Generate Campaign Email with AI
            </h2>
          </div>
          <button
            type="button"
            aria-label="Close AI generator"
            onClick={onClose}
            className="text-[#71717A] hover:text-white"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <p className="text-xs font-light text-[#A1A1AA]">
          Generates ONE reusable template using your spreadsheet placeholders (such as{" "}
          {availablePlaceholders.slice(0, 5).map((p) => `{{${p}}}`).join(", ")})
          — never calls AI separately per recipient.
        </p>

        {error && (
          <Alert variant="error" className="text-xs">
            {error}
          </Alert>
        )}

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <div className="space-y-1">
            <Label htmlFor="ai-purpose">Campaign Purpose *</Label>
            <Input
              id="ai-purpose"
              placeholder="e.g. Introduce our recruitment services"
              value={purpose}
              onChange={(e) => setPurpose(e.target.value)}
            />
          </div>
          <div className="space-y-1">
            <Label htmlFor="ai-audience">Target Audience *</Label>
            <Input
              id="ai-audience"
              placeholder="e.g. HR Managers"
              value={audience}
              onChange={(e) => setAudience(e.target.value)}
            />
          </div>
          <div className="space-y-1">
            <Label htmlFor="ai-product">Product or Service</Label>
            <Input
              id="ai-product"
              placeholder="Optional offering name"
              value={product}
              onChange={(e) => setProduct(e.target.value)}
            />
          </div>
          <div className="space-y-1">
            <Label htmlFor="ai-cta">Call to Action</Label>
            <Input
              id="ai-cta"
              placeholder="e.g. Reply for a 15-minute intro call"
              value={cta}
              onChange={(e) => setCta(e.target.value)}
            />
          </div>
          <div className="space-y-1">
            <Label htmlFor="ai-tone">Tone</Label>
            <select
              id="ai-tone"
              value={tone}
              onChange={(e) => setTone(e.target.value)}
              className="h-10 w-full border border-white/10 bg-[#0A0A0A] px-3 text-sm font-light text-white"
            >
              <option value="professional">Professional</option>
              <option value="formal">Formal</option>
              <option value="friendly">Friendly</option>
              <option value="persuasive">Persuasive</option>
              <option value="polite">Polite</option>
              <option value="confident">Confident</option>
            </select>
          </div>
          <div className="space-y-1">
            <Label htmlFor="ai-language">Language</Label>
            <select
              id="ai-language"
              value={language}
              onChange={(e) => setLanguage(e.target.value)}
              className="h-10 w-full border border-white/10 bg-[#0A0A0A] px-3 text-sm font-light text-white"
            >
              <option value="English">English</option>
              <option value="Hindi">Hindi</option>
              <option value="Hinglish">Hinglish</option>
              <option value="Spanish">Spanish</option>
              <option value="French">French</option>
              <option value="German">German</option>
            </select>
          </div>
        </div>

        <div className="space-y-1">
          <Label htmlFor="ai-keypoints">Key Points (one per line)</Label>
          <textarea
            id="ai-keypoints"
            rows={3}
            value={keyPoints}
            onChange={(e) => setKeyPoints(e.target.value)}
            placeholder="Pre-vetted engineering candidates&#10;Faster hiring turnaround"
            className="w-full border border-white/10 bg-[#0A0A0A] p-3 text-xs font-light text-white focus:border-[#6366F1] focus:outline-none"
          />
        </div>

        <div className="flex justify-end">
          <Button
            type="button"
            disabled={!purpose.trim() || !audience.trim() || isGenerating}
            onClick={() => void handleGenerate()}
          >
            <Sparkles className="h-3.5 w-3.5" />
            {isGenerating ? "Generating Template..." : "Generate Template"}
          </Button>
        </div>

        {draftSubject && (
          <div className="border-t border-white/10 pt-4 space-y-3">
            <p className="text-xs font-normal text-white">
              Generated Subject: {draftSubject}
            </p>
            {alternatives.length > 0 && (
              <div className="space-y-1">
                <p className="text-[11px] text-[#71717A]">
                  Alternative Subjects (click to use):
                </p>
                <div className="flex flex-wrap gap-2">
                  {alternatives.map((alt) => (
                    <button
                      key={alt}
                      type="button"
                      onClick={() => setDraftSubject(alt)}
                      className="border border-white/10 bg-[#18181B] px-2.5 py-1 text-xs font-light text-[#A1A1AA] hover:border-[#6366F1] hover:text-white"
                    >
                      {alt}
                    </button>
                  ))}
                </div>
              </div>
            )}
            <pre className="max-h-40 overflow-y-auto whitespace-pre-wrap border border-white/10 bg-[#0A0A0A] p-3 text-xs font-light text-[#A1A1AA]">
              {draftBody}
            </pre>
            <div className="flex justify-end gap-2">
              <Button type="button" variant="outline" size="sm" onClick={onClose}>
                Cancel
              </Button>
              <Button
                type="button"
                size="sm"
                onClick={() => {
                  onApplyTemplate(draftSubject, draftBody);
                  onClose();
                }}
              >
                Use Template in Editor
              </Button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
