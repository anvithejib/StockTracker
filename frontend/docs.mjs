import { copyFileSync } from "node:fs";
for (const file of [
  "swagger-ui.css",
  "swagger-ui-bundle.js",
  "LICENSE",
  "NOTICE",
])
  copyFileSync("node_modules/swagger-ui-dist/" + file, "dist/assets/" + file);
copyFileSync("public/api-docs.js", "dist/assets/api-docs.js");
