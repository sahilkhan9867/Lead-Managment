import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const { request } = vi.hoisted(() => ({ request: vi.fn() }));

vi.mock("../api/client", () => ({
  apiRequest: request,
  ApiError: class extends Error {
    constructor(message: string, readonly status: number, readonly fields: Record<string, string[]> = {}) {
      super(message);
    }
  },
}));

import { ApiError } from "../api/client";
import { LeadForm } from "./LeadForm";

describe("manual lead form", () => {
  afterEach(() => cleanup());

  beforeEach(() => {
    request.mockReset();
    request.mockResolvedValue([]);
  });

  it("submits a lead and displays the normalized value returned by the API", async () => {
    request.mockResolvedValueOnce([]).mockResolvedValueOnce({
      id: 7,
      normalized_contact_name: "maya chen",
      contact_name: "Maya Chen",
      designation: "",
      company: null,
      business_email: "maya@example.com",
      phone: "",
      city: "",
      country: "",
      industry: "",
      source: "Manual entry",
      logistics_needs: "",
      trade_lanes: "",
    });
    render(<LeadForm />);

    fireEvent.change(await screen.findByRole("textbox", { name: "Contact name" }), {
      target: { value: "Maya Chen" },
    });
    fireEvent.change(screen.getByRole("textbox", { name: "Business email" }), {
      target: { value: "maya@example.com" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save lead" }));

    expect((await screen.findByRole("status")).textContent).toContain("maya chen");
    expect(request).toHaveBeenLastCalledWith("/api/leads/", expect.objectContaining({ method: "POST" }));
  });

  it("shows server validation beside the invalid field", async () => {
    render(<LeadForm />);
    await screen.findByRole("textbox", { name: "Contact name" });
    request.mockRejectedValueOnce(new ApiError("Invalid email.", 400, {
      business_email: ["Enter a valid email address."],
    }));

    fireEvent.change(screen.getByRole("textbox", { name: "Contact name" }), {
      target: { value: "Maya Chen" },
    });
    fireEvent.change(screen.getByRole("textbox", { name: "Business email" }), {
      target: { value: "bad" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save lead" }));

    await waitFor(() => expect(screen.getByText("Enter a valid email address.")).toBeTruthy());
    expect(screen.getByRole("textbox", { name: "Business email" }).getAttribute("aria-invalid")).toBe("true");
  });

  it("creates a company inline so a company can satisfy minimum intake", async () => {
    request
      .mockResolvedValueOnce([])
      .mockResolvedValueOnce({ id: 12, name: "Example Logistics" })
      .mockResolvedValueOnce({
        id: 19,
        normalized_contact_name: "morgan lee",
        contact_name: "Morgan Lee",
        designation: "",
        company: 12,
        business_email: "",
        phone: "",
        city: "",
        country: "",
        industry: "",
        source: "Manual entry",
        logistics_needs: "",
        trade_lanes: "",
      });
    render(<LeadForm />);

    fireEvent.click(await screen.findByRole("button", { name: "Add a company" }));
    fireEvent.change(screen.getByRole("textbox", { name: "Company name" }), {
      target: { value: "Example Logistics" },
    });
    fireEvent.change(screen.getByRole("textbox", { name: "Contact name" }), {
      target: { value: "Morgan Lee" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save company" }));
    await screen.findByRole("option", { name: "Example Logistics" });
    fireEvent.click(screen.getByRole("button", { name: "Save lead" }));

    expect((await screen.findByRole("status")).textContent).toContain("morgan lee");
    expect(request).toHaveBeenLastCalledWith("/api/leads/", expect.objectContaining({
      method: "POST",
      body: expect.stringContaining('"company":12'),
    }));
  });
});
