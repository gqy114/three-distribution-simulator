import { readFile, writeFile } from "node:fs/promises";

const dist = new URL("../dist/", import.meta.url);
const read = filename => readFile(new URL(filename, dist), "utf8");
let html = await read("index.html");
const scriptTag = /<script type="module" crossorigin src="\/(assets\/[^"]+\.js)"><\/script>/;
const stylesheetTag = /<link rel="stylesheet" crossorigin href="\/(assets\/[^"]+\.css)">/;
const scriptMatch = html.match(scriptTag);
const styleMatch = html.match(stylesheetTag);
if (!scriptMatch || !styleMatch) {
  throw new Error("Expected a single Vite entry script and stylesheet for the offline demo.");
}
const [script, style, licenses, fontLicense] = await Promise.all([
  read(scriptMatch[1]),
  read(styleMatch[1]),
  read("licenses.txt"),
  readFile(new URL("../node_modules/@fontsource/ibm-plex-mono/LICENSE", import.meta.url), "utf8"),
]);
if (/url\(\s*['"]?\/assets\//.test(style) || !style.includes("data:font/woff2")) {
  throw new Error("Offline demo styles must embed the font and other assets.");
}
html = html
  .replace(scriptTag, () => '<script type="module">\n' + script.replace(/<\/script/gi, "<\\/script") + "\n</script>")
  .replace(stylesheetTag, () => "<style>\n" + style + "\n</style>");
const notice = (licenses + "\n\n" + fontLicense).replaceAll("--", "- -");
const filename = "三次分配实验台-控制台演示.html";
await writeFile(new URL(filename, dist), html + "\n<!--\n" + notice + "\n-->\n", "utf8");
console.log("dist/" + filename);
