import { defineConfig } from "astro/config";

// SITE_BASE lets the Pages workflow set the sub-path, e.g. SITE_BASE=/cloud-ir-runbook
export default defineConfig({
  base: process.env.SITE_BASE ?? "/",
  trailingSlash: "ignore",
  build: { format: "directory" },
});
