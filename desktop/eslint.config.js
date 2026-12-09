// Flat config: type-aware linting for the PocketLLM desktop frontend.
import js from "@eslint/js";
import globals from "globals";
import tseslint from "typescript-eslint";
import reactHooks from "eslint-plugin-react-hooks";

export default tseslint.config(
  // .test-build holds the JS that `npm test` compiles from src/ so the Node
  // runner can import it. Linting a generated file reports the same issue
  // twice and offers nowhere to fix it.
  { ignores: ["dist", "src-tauri/target", ".test-build"] },
  js.configs.recommended,
  ...tseslint.configs.recommended,
  {
    files: ["src/**/*.{ts,tsx}"],
    languageOptions: {
      ecmaVersion: 2022,
      globals: globals.browser,
    },
    plugins: { "react-hooks": reactHooks },
    rules: {
      ...reactHooks.configs.recommended.rules,
      "@typescript-eslint/no-unused-vars": [
        "error",
        { argsIgnorePattern: "^_", varsIgnorePattern: "^_" },
      ],
      // Keeps the daemon contract honest: any `any` here hides a schema drift.
      "@typescript-eslint/no-explicit-any": "error",
      eqeqeq: ["error", "smart"],
      "no-console": ["warn", { allow: ["warn", "error"] }],
    },
  }
,
  {
    // The test runner's files are Node, not browser: they read styles.css off
    // disk and resolve paths from import.meta.url.
    files: ["tests/**/*.mjs"],
    languageOptions: {
      ecmaVersion: 2022,
      globals: globals.node,
    },
  }
);
