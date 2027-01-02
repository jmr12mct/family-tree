import js from "@eslint/js";
import globals from "globals";
import reactHooks from "eslint-plugin-react-hooks";
import reactRefresh from "eslint-plugin-react-refresh";
import tseslint from "typescript-eslint";

const STORAGE_AND_XSS_RESTRICTED_SYNTAX = [
  {
    selector: "JSXAttribute[name.name='dangerouslySetInnerHTML']",
    message: "dangerouslySetInnerHTML is forbidden by security policy.",
  },
  {
    selector: "Property[key.name='dangerouslySetInnerHTML']",
    message: "dangerouslySetInnerHTML is forbidden by security policy.",
  },
  {
    selector: "MemberExpression[property.name='innerHTML']",
    message: "innerHTML is forbidden by security policy.",
  },
  {
    selector: "MemberExpression[property.name='outerHTML']",
    message: "outerHTML is forbidden by security policy.",
  },
  {
    selector: "MemberExpression[property.name='localStorage']",
    message: "localStorage is forbidden; personal data must persist only in local SQLite.",
  },
  {
    selector: "MemberExpression[property.name='sessionStorage']",
    message: "sessionStorage is forbidden; personal data must persist only in local SQLite.",
  },
  {
    selector: "MemberExpression[computed=true][property.value='innerHTML']",
    message: "innerHTML is forbidden by security policy.",
  },
  {
    selector: "MemberExpression[computed=true][property.value='outerHTML']",
    message: "outerHTML is forbidden by security policy.",
  },
  {
    selector: "MemberExpression[computed=true][property.value='localStorage']",
    message: "localStorage is forbidden; personal data must persist only in local SQLite.",
  },
  {
    selector: "MemberExpression[computed=true][property.value='sessionStorage']",
    message: "sessionStorage is forbidden; personal data must persist only in local SQLite.",
  },
];

export default tseslint.config(
  { ignores: ["dist", "node_modules", "src/api/schema.d.ts", "playwright-report", "test-results"] },
  {
    extends: [js.configs.recommended, ...tseslint.configs.recommended],
    files: ["**/*.{ts,tsx,js}"],
    languageOptions: {
      ecmaVersion: 2023,
      globals: globals.browser,
    },
    plugins: {
      "react-hooks": reactHooks,
      "react-refresh": reactRefresh,
    },
    rules: {
      ...reactHooks.configs.recommended.rules,
      "react-refresh/only-export-components": [
        "warn",
        { allowConstantExport: true },
      ],
      "no-restricted-globals": [
        "error",
        {
          name: "localStorage",
          message: "localStorage is forbidden; personal data must persist only in local SQLite.",
        },
        {
          name: "sessionStorage",
          message: "sessionStorage is forbidden; personal data must persist only in local SQLite.",
        },
      ],
      "no-restricted-properties": [
        "error",
        {
          object: "window",
          property: "localStorage",
          message: "window.localStorage is forbidden.",
        },
        {
          object: "window",
          property: "sessionStorage",
          message: "window.sessionStorage is forbidden.",
        },
        {
          object: "globalThis",
          property: "localStorage",
          message: "globalThis.localStorage is forbidden.",
        },
        {
          object: "globalThis",
          property: "sessionStorage",
          message: "globalThis.sessionStorage is forbidden.",
        },
      ],
      "no-restricted-syntax": ["error", ...STORAGE_AND_XSS_RESTRICTED_SYNTAX],
    },
  },
  {
    files: ["playwright.config.ts", "tests/e2e/**/*.ts"],
    languageOptions: {
      globals: {
        ...globals.browser,
        ...globals.node,
      },
    },
  },
  {
    files: ["src/**/*.{ts,tsx}"],
    ignores: ["src/layout/**"],
    rules: {
      "no-restricted-imports": [
        "error",
        {
          paths: [
            {
              name: "d3-dag",
              message: "Direct d3-dag imports are restricted to src/layout/**.",
            },
          ],
          patterns: [
            {
              group: ["d3-dag/*"],
              message: "Direct d3-dag imports are restricted to src/layout/**.",
            },
          ],
        },
      ],
    },
  },
);
