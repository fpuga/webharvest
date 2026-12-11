// Node extractors for the webharvest benchmark, called by bench/extractors/node.py.
//
// Usage: node extract.mjs <defuddle|readability-turndown> <page-url> < page.html
// Prints one JSON object: {markdown, author, published, version}.
//
// The page URL is passed so relative links resolve as they would on a live
// fetch: the CLIs of these tools only know it when they fetch the URL themselves.

import {createRequire} from "node:module";
import {readFileSync} from "node:fs";

import {Readability} from "@mozilla/readability";
import {Defuddle} from "defuddle/node";
import {JSDOM, VirtualConsole} from "jsdom";
import TurndownService from "turndown";
import turndownPluginGfm from "@joplin/turndown-plugin-gfm";

const require = createRequire(import.meta.url);

// defuddle's CLI parses with linkedom plus its polyfills; this helper is not in
// the package's "exports", so it is loaded by path.
const {
    parseLinkedomHTML,
} = require("./node_modules/defuddle/dist/utils/linkedom-compat.js");

function versionOf(name) {
    return require(`./node_modules/${name}/package.json`).version;
}

async function runDefuddle(html, url) {
    // Same calls as `defuddle parse --markdown --json`, with the page URL.
    const document = parseLinkedomHTML(html, url);
    const result = await Defuddle(document, url, {
        markdown: true,
        separateMarkdown: true,
    });
    return {
        markdown: result.contentMarkdown ?? result.content,
        author: result.author || null,
        published: result.published || null,
        version: versionOf("defuddle"),
    };
}

function runReadabilityTurndown(html, url) {
    // Scripts are not run and console noise from page CSS is dropped.
    const dom = new JSDOM(html, {url, virtualConsole: new VirtualConsole()});
    const article = new Readability(dom.window.document).parse();
    const turndown = new TurndownService({
        headingStyle: "atx",
        codeBlockStyle: "fenced",
        bulletListMarker: "-",
    });
    turndown.use(turndownPluginGfm.gfm);
    return {
        markdown: article ? turndown.turndown(article.content ?? "") : "",
        author: article?.byline || null,
        published: article?.publishedTime || null,
        version: [
            `@mozilla/readability ${versionOf("@mozilla/readability")}`,
            `turndown ${versionOf("turndown")}`,
            `@joplin/turndown-plugin-gfm ${versionOf("@joplin/turndown-plugin-gfm")}`,
            `jsdom ${versionOf("jsdom")}`,
        ].join(", "),
    };
}

const [tool, url] = process.argv.slice(2);
const html = readFileSync(0, "utf8");
const runners = {defuddle: runDefuddle, "readability-turndown": runReadabilityTurndown};
if (!(tool in runners) || !url) {
    process.stderr.write(
        "usage: node extract.mjs <defuddle|readability-turndown> <page-url> < page.html\n"
    );
    process.exit(2);
}
process.stdout.write(JSON.stringify(await runners[tool](html, url)));
