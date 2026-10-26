import { fireEvent, render, screen } from "@testing-library/react";
import { useState } from "react";
import { describe, expect, it } from "vitest";

import { AppShell } from "./AppShell";
import { DataTable } from "./DataTable";
import { TextField } from "./TextField";

describe("shared UI components", () => {
  it("associates a validation message with its field", () => {
    render(<TextField label="Work email" name="email" error="Enter a valid email." />);

    const field = screen.getByRole("textbox", { name: "Work email" });
    expect(field.getAttribute("aria-invalid")).toBe("true");
    expect(field.getAttribute("aria-describedby")).toBe("email-error");
    expect(screen.getByText("Enter a valid email.")).toBeTruthy();
  });

  it("renders an accessible empty table state", () => {
    render(
      <DataTable
        rows={[]}
        columns={[{ key: "name", header: "Name", render: (row: { name: string }) => row.name }]}
        getRowKey={(row) => row.name}
        label="Leads"
        emptyMessage="No leads found."
      />,
    );

    expect(screen.getByRole("region", { name: "No leads found." })).toBeTruthy();
    expect(screen.queryByRole("table")).toBeNull();
  });

  it("renders shared navigation landmarks", () => {
    render(
      <AppShell navigation={[{ href: "/leads", label: "Leads" }]}>
        <p>Page content</p>
      </AppShell>,
    );

    expect(screen.getByRole("navigation", { name: "Main navigation" })).toBeTruthy();
    expect(screen.getByRole("link", { name: "Leads" }).getAttribute("href")).toBe("/leads");
  });

  it("keeps controlled fields editable", () => {
    function ControlledField() {
      const [value, setValue] = useState("");
      return <TextField label="Username" value={value} onChange={(event) => setValue(event.target.value)} />;
    }

    render(<ControlledField />);
    const field = screen.getByRole("textbox", { name: "Username" });
    fireEvent.change(field, { target: { value: "caller" } });
    expect((field as HTMLInputElement).value).toBe("caller");
  });
});
