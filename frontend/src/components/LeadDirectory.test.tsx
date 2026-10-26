import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const { request } = vi.hoisted(() => ({ request: vi.fn() }));

vi.mock("../api/client", () => ({ apiRequest: request, ApiError: class extends Error {} }));

import { LeadDirectory } from "./LeadDirectory";

const page = {
  count: 1,
  next: null,
  previous: null,
  results: [{
    id: 1,
    contact_name: "Maya Chen",
    company: null,
    business_email: "maya@example.com",
    phone: "",
    stage: "discovered",
    owner: null,
    industry: "Logistics",
    source: "Manual entry",
    city: "Singapore",
    country: "Singapore",
  }],
};

describe("lead directory", () => {
  beforeEach(() => {
    request.mockReset();
    request.mockImplementation((path: string) =>
      path === "/api/companies/choices/" ? Promise.resolve([]) : Promise.resolve(page),
    );
  });
  afterEach(() => cleanup());

  it("shows paginated leads and sends search and filter values to the API", async () => {
    render(<LeadDirectory />);

    expect(await screen.findByRole("link", { name: "Maya Chen" })).toBeTruthy();
    expect(screen.getByText("1 lead")).toBeTruthy();
    fireEvent.change(screen.getByRole("searchbox", { name: "Search contacts and companies" }), {
      target: { value: "Maya" },
    });
    fireEvent.change(screen.getByRole("textbox", { name: "City" }), {
      target: { value: "Singapore" },
    });
    fireEvent.change(screen.getByLabelText("Created from"), {
      target: { value: "2026-10-01" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Apply filters" }));

    await waitFor(() => expect(request).toHaveBeenCalledWith(
      "/api/leads/?search=Maya&city=Singapore&created_after=2026-10-01&page=1",
    ));
    expect(screen.getByRole("link", { name: "Maya Chen" })).toBeTruthy();
  });
});
