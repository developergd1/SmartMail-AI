import { useState } from "react";
import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { SpreadsheetRecipientPicker } from "@/components/email/SpreadsheetRecipientPicker";
import type { AiRecipientExtractData } from "@/types/aiAssistant.types";

const INITIAL_DATA: AiRecipientExtractData = {
  filename: "hr_contacts.xlsx",
  file_format: "xlsx",
  total_rows: 4,
  valid_count: 2,
  duplicate_count: 1,
  invalid_count: 1,
  recipients: [
    {
      email: "alice@acme.com",
      name: "Alice",
      company: "Acme",
      row_number: 2,
      sheet_name: "Sheet1",
    },
    {
      email: "bob@beta.io",
      name: "Bob",
      company: "Beta",
      row_number: 3,
      sheet_name: "Sheet1",
    },
  ],
  duplicates: [
    {
      raw_value: "alice@acme.com",
      email: "alice@acme.com",
      name: "Alice Dup",
      company: "Acme",
      row_number: 4,
      sheet_name: "Sheet1",
      reason: "Duplicate email (already in Row 2)",
      first_seen_row: 2,
    },
  ],
  invalid_items: [
    {
      raw_value: "hr at gamma.com",
      email: null,
      name: "Priya",
      company: "Gamma",
      row_number: 5,
      sheet_name: "Sheet1",
      reason: "Missing '@' symbol (not an email address)",
    },
  ],
  invalid_samples: ["hr at gamma.com"],
};

function Harness() {
  const [data, setData] = useState<AiRecipientExtractData | null>(INITIAL_DATA);
  const [selected, setSelected] = useState<string[]>([
    "alice@acme.com",
    "bob@beta.io",
  ]);
  const [target, setTarget] = useState<"to" | "bcc">("to");

  return (
    <div>
      <div data-testid="selected-list">{selected.join(",")}</div>
      <SpreadsheetRecipientPicker
        extractResult={data}
        selectedEmails={selected}
        targetField={target}
        totalUniqueCount={selected.length}
        uploadError={null}
        onSelectedEmailsChange={setSelected}
        onTargetFieldChange={setTarget}
        onExtractResultChange={setData}
        onClearFile={() => setData(null)}
      />
    </div>
  );
}

describe("SpreadsheetRecipientPicker duplicate and invalid review", () => {
  it("shows duplicate and invalid entries, blocks non-email promotion, and moves fixed email to Valid", () => {
    render(<Harness />);

    // Open Duplicates tab
    fireEvent.click(screen.getByRole("tab", { name: /1 duplicates/i }));
    expect(screen.getByDisplayValue("alice@acme.com")).toBeInTheDocument();
    expect(
      screen.getByText("Duplicate email (already in Row 2)")
    ).toBeInTheDocument();

    // Open Invalid tab
    fireEvent.click(screen.getByRole("tab", { name: /1 invalid/i }));
    const editInput = screen.getByLabelText(/Edit invalid email from row 5/i);
    expect(editInput).toHaveValue("hr at gamma.com");

    // Trying to promote malformed value keeps it invalid with an inline error
    fireEvent.click(screen.getByRole("button", { name: /Move to Valid/i }));
    expect(
      screen.getByText(/Enter a valid email address/i)
    ).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: /1 invalid/i })).toBeInTheDocument();

    // Fix the address and move to Valid
    fireEvent.change(editInput, { target: { value: "hr@gamma.com" } });
    fireEvent.click(screen.getByRole("button", { name: /Move to Valid/i }));

    expect(screen.getByRole("tab", { name: /3 valid/i })).toBeInTheDocument();
    expect(
      screen.queryByRole("tab", { name: /invalid/i })
    ).not.toBeInTheDocument();
    expect(screen.getByTestId("selected-list").textContent).toContain(
      "hr@gamma.com"
    );

    // Switch back to Valid tab and confirm it appears
    fireEvent.click(screen.getByRole("tab", { name: /3 valid/i }));
    expect(screen.getByText("hr@gamma.com")).toBeInTheDocument();
  });
});
