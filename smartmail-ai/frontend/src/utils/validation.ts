export interface PasswordRuleResult {
  id: string;
  label: string;
  met: boolean;
  errorMessage: string;
}

export function validateEmailFormat(email: string): string | null {
  const trimmed = email.trim();
  if (!trimmed) {
    return "Email address is required.";
  }
  const emailPattern = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
  if (!emailPattern.test(trimmed)) {
    return "Please enter a valid email address.";
  }
  return null;
}

export function getPasswordChecks(password: string): PasswordRuleResult[] {
  return [
    {
      id: "length",
      label: "At least 8 characters (max 128)",
      met: password.length >= 8 && password.length <= 128,
      errorMessage: "Password must be between 8 and 128 characters long.",
    },
    {
      id: "uppercase",
      label: "One uppercase letter (A-Z)",
      met: /[A-Z]/.test(password),
      errorMessage: "Password must include at least one uppercase letter.",
    },
    {
      id: "lowercase",
      label: "One lowercase letter (a-z)",
      met: /[a-z]/.test(password),
      errorMessage: "Password must include at least one lowercase letter.",
    },
    {
      id: "number",
      label: "One number (0-9)",
      met: /\d/.test(password),
      errorMessage: "Password must include at least one number.",
    },
    {
      id: "special",
      label: "One special character (!@#$%^&*...)",
      met: /[^A-Za-z0-9]/.test(password),
      errorMessage: "Password must include at least one special character.",
    },
  ];
}

export function validatePasswordStrength(password: string): string | null {
  const failed = getPasswordChecks(password).find((rule) => !rule.met);
  return failed ? failed.errorMessage : null;
}

const PLACEHOLDER_BRACKET_RE = /\[([A-Za-z][A-Za-z0-9\s/_-]{1,40})\]/g;

export function findUnfilledPlaceholders(subject: string, body: string): string[] {
  const found = new Set<string>();
  for (const source of [subject, body]) {
    const plain = source.replace(/<[^>]+>/g, " ");
    let match: RegExpExecArray | null;
    PLACEHOLDER_BRACKET_RE.lastIndex = 0;
    while ((match = PLACEHOLDER_BRACKET_RE.exec(plain)) !== null) {
      found.add(`[${match[1]}]`);
      if (found.size >= 5) break;
    }
  }
  return Array.from(found);
}
