import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import Markdown from "@/components/Markdown";

describe("Markdown", () => {
  it("prikazuje naslove, liste i podebljan tekst", () => {
    render(<Markdown content={"## Naslov\n\nPobednik je **Tim A** sa 41 poenom.\n\n1. Tim A\n2. Tim B\n\n- prva\n- druga"} />);
    expect(screen.getByRole("heading", { name: "Naslov" })).toBeInTheDocument();
    expect(screen.getByText("Tim A", { selector: "strong" })).toBeInTheDocument();
    expect(screen.getAllByRole("list")).toHaveLength(2);
    expect(screen.getAllByRole("listitem")).toHaveLength(4);
  });

  it("ne izvršava HTML koji bi model mogao da napiše", () => {
    const { container } = render(<Markdown content={'<img src=x onerror="alert(1)"> <script>alert(1)</script>'} />);
    expect(container.querySelector("img")).toBeNull();
    expect(container.querySelector("script")).toBeNull();
    expect(container.textContent).toContain("<script>");
  });
});
