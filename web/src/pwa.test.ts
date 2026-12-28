import { describe, expect, it } from "vitest";
import html from "../index.html?raw";
import manifestText from "../public/manifest.webmanifest?raw";

const files = Object.keys(import.meta.glob("../public/*.png", { query: "?url" }));

describe("installable web app", () => {
  const manifest = JSON.parse(manifestText);

  it("has a name, a start page and standalone display", () => {
    expect(manifest).toMatchObject({ name: "OrbitHR", start_url: "/", display: "standalone" });
  });

  it("points only at icons that exist, including a 512 pixel one", () => {
    for (const icon of manifest.icons) expect(files).toContain(`../public${icon.src}`);
    expect(manifest.icons.some((i: { sizes: string }) => i.sizes === "512x512")).toBe(true);
  });

  it("is linked from the page", () => {
    expect(html).toContain('rel="manifest" href="/manifest.webmanifest"');
    expect(html).toContain('name="theme-color"');
  });
});
