import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import SettingsModal from "./SettingsModal";

beforeEach(() => localStorage.clear());

const open = (props = {}) => {
  const onClose = vi.fn();
  const onKeyChange = vi.fn();
  render(<SettingsModal open onClose={onClose} onKeyChange={onKeyChange} {...props} />);
  return { onClose, onKeyChange };
};

describe("SettingsModal", () => {
  it("has one Save button, after both key fields", () => {
    open();
    const save = screen.getByRole("button", { name: "שמור" });
    const fields = screen.getAllByPlaceholderText(/sk-ant|AIza/);
    expect(fields).toHaveLength(2);
    for (const field of fields) {
      expect(field.compareDocumentPosition(save) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    }
  });

  it("saves a YouTube key typed on its own, without an Anthropic key", () => {
    const { onClose, onKeyChange } = open();
    fireEvent.change(screen.getByPlaceholderText("AIza..."), { target: { value: " AIzaTestKey " } });
    fireEvent.click(screen.getByRole("button", { name: "שמור" }));
    expect(localStorage.getItem("classroom_youtube_api_key")).toBe("AIzaTestKey");
    expect(localStorage.getItem("classroom_anthropic_api_key")).toBeNull();
    expect(onKeyChange).toHaveBeenCalled();
    expect(onClose).toHaveBeenCalled();
  });

  it("saves both keys at once", () => {
    open();
    fireEvent.change(screen.getByPlaceholderText("sk-ant-..."), { target: { value: "sk-ant-x" } });
    fireEvent.change(screen.getByPlaceholderText("AIza..."), { target: { value: "AIzaY" } });
    fireEvent.click(screen.getByRole("button", { name: "שמור" }));
    expect(localStorage.getItem("classroom_anthropic_api_key")).toBe("sk-ant-x");
    expect(localStorage.getItem("classroom_youtube_api_key")).toBe("AIzaY");
  });
});
