import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { ApiError, NetworkError } from "../../api/client.js";
import { ErrorState } from "./States.jsx";

describe("ErrorState", () => {
  it("labels fetch connection failures as backend unreachable", () => {
    render(<ErrorState error={new NetworkError("Failed to fetch")} />);
    expect(screen.getByText("Backend unreachable")).toBeInTheDocument();
  });

  it("shows 403 as a permission error", () => {
    render(<ErrorState error={new ApiError("Forbidden", { status: 403 })} />);
    expect(screen.getByText("Forbidden")).toBeInTheDocument();
    expect(screen.queryByText("Backend unreachable")).not.toBeInTheDocument();
  });

  it("shows 500 as a server processing error and preserves its useful detail", () => {
    render(<ErrorState error={new ApiError("OCR processing failed. Retry the cheque.", { status: 500 })} />);
    expect(screen.getByText("Server error")).toBeInTheDocument();
    expect(screen.getByText("OCR processing failed. Retry the cheque.")).toBeInTheDocument();
    expect(screen.queryByText("Backend unreachable")).not.toBeInTheDocument();
  });
});
