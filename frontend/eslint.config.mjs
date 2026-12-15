import parser from "@babel/eslint-parser";

export default [
  {
    files: ["**/*.ts", "**/*.tsx"],
    languageOptions: {
      parser,
      parserOptions: {
        requireConfigFile: false,
        babelOptions: {
          babelrc: false,
          configFile: false,
          parserOpts: { plugins: ["typescript", "jsx"] },
        },
      },
    },
    // 类型检查由 tsc 执行。这里约束运行时语法和显式 any。
    rules: {
      eqeqeq: "error",
      "no-debugger": "error",
      "no-unreachable": "error",
      "no-restricted-syntax": ["error", {
        selector: "TSAnyKeyword",
        message: "请使用具体类型，或用 unknown 接收并校验未知数据。",
      }],
    },
  },
];

