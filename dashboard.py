"""Create a self-contained, offline HTML report of Markdown link findings."""
import argparse
import json
import re
from collections import Counter
from difflib import get_close_matches, SequenceMatcher
from html import escape
from itertools import chain
from typing import NamedTuple
from urllib.parse import quote
from pathlib import Path
from string import Template
from tempfile import TemporaryDirectory

from check_links import Finding, copyable_destination, display_text, lookup_url, scan
from diagnose import compatible_slug


HINTS = {
    "missing": "Check the spelling and capitalization of the path. If the file moved, update the link relative to its source.",
    "missing anchor": "Open the destination page and compare the heading with the fragment. Use the diagnose command for similar IDs.",
    "ambiguous anchor": "Look for duplicate HTML IDs or a marker that shares a heading ID. Choose a unique destination.",
    "outside root": "Check the scan root and the number of parent directories in the path.",
    "symlink path": "Use a direct path within the project. The checker skips symbolic links.",
    "not a directory": "The target is a file. Remove the trailing slash, %2F or /. from the path.",
    "invalid path": "Check the path syntax and percent encoding.",
    "invalid fragment": "Use UTF-8 after # and remove any NUL byte (%00). Check the rendered heading ID.",
    "invalid UTF-8": "Verify the file encoding before saving a UTF-8 copy.",
}


class RepairPreview(NamedTuple):
    destination: str
    heading: str | None
    line: int | None


PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src $scripts; base-uri 'none'; form-action 'none'">
<title>$title · Codex OSS Starter</title>
<style>
:root{
  color-scheme:light dark;
  --paper:#f3f6fa;--surface:#fff;--text:#152338;--muted:#4b607a;--line:#d6e0ec;
  --control:#b3c2d5;--well:#edf2f8;--accent:#086752;--soft:#ddf6ed;--ink:#0a5548;
  --alert:#fff0dc;--amber:#823d08;--error:#ffede9;--red:#8e382b;--focus:#2179cf;
}
@media(prefers-color-scheme:dark){
  :root{
    --paper:#0b111c;--surface:#131e2e;--text:#f2f6ff;--muted:#afc1da;--line:#2f4058;
    --control:#516784;--well:#1c2a40;--accent:#73e7c1;--soft:#123933;--ink:#8af0d3;
    --alert:#3c2b22;--amber:#ffc496;--error:#402729;--red:#ffb4a6;--focus:#79caff;
  }
}
*{box-sizing:border-box}
body{margin:0;background:var(--paper);color:var(--text);font:16px/1.5 system-ui,sans-serif}
main{width:min(960px,92%);margin:clamp(14px,4vh,44px) auto}
header{color:white;overflow-wrap:anywhere;border-radius:18px;padding:clamp(18px,3vw,32px);
  border:1px solid #30425c;background:radial-gradient(ellipse at 100% 100%,#13595377,transparent 65%),
  radial-gradient(#7798ae30 1px,transparent 1px) 0 0 / 18px 18px,linear-gradient(120deg,#172338,#0b1220)}
.brand{display:flex;align-items:center;gap:10px;color:#88e5cf;letter-spacing:.1em;
  text-transform:uppercase;font:700 12px/1.5 ui-monospace,monospace}
.brand svg{flex:none}
h1{font-size:clamp(26px,5vw,40px);letter-spacing:-.04em;margin:12px 0 20px;line-height:1.1}
.stats{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;
  border-top:1px solid #40516b;padding-top:16px;color:#d7e3f2;font-size:14px;line-height:1.3}
.stats div+div{border-left:1px solid #40516b;padding-left:clamp(10px,3vw,30px)}
.stats strong{display:block;color:white;font-size:clamp(24px,4vw,34px);font-variant-numeric:tabular-nums}
h2{font-size:21px;letter-spacing:-.025em;margin:24px 0 12px}
a{color:var(--accent);text-underline-offset:3px}
html{scrollbar-gutter:stable}
form{display:flex;gap:10px;flex-wrap:wrap}
input,select,button{border:1px solid var(--control);border-radius:9px;background:var(--surface);
  padding:11px 14px;font:inherit;color:inherit;min-width:0;max-width:100%}
input{flex:1 1 260px;accent-color:var(--accent)}
input::placeholder{color:var(--muted)}
button{background:var(--accent);color:var(--surface);cursor:pointer;font-weight:600}
button:hover:not(:disabled){filter:brightness(1.08)}
.check{display:flex;align-items:center;gap:8px;padding:0 8px}
.check input{flex:none;width:18px;height:18px;margin:0}
:focus-visible{outline:3px solid var(--focus);outline-offset:2px}
details{background:var(--surface);border:1px solid var(--line);border-radius:12px;margin-bottom:10px;overflow-wrap:anywhere}
details[open]{border-color:var(--control);box-shadow:0 6px 20px #13243a0a}
summary{cursor:pointer;padding:16px;font-weight:600}
summary::marker{color:var(--accent)}
summary:hover{background:var(--well);border-radius:12px}
.tag{display:inline-block;background:var(--alert);color:var(--amber);padding:3px 10px;
  border-radius:7px;font-size:14px;margin-right:12px}
code{display:block;margin:6px 0 0 20px;color:var(--muted);white-space:pre-wrap;font:400 15px/1.55 ui-monospace,monospace}
.preview{margin:0;padding:16px 22px 4px;background:var(--well);border-top:1px solid var(--line)}
.preview dt{font-size:13px;font-weight:600;color:var(--muted)}
.preview dd{margin:4px 0 12px}
.preview code{margin:0;padding:9px 12px;border-radius:7px;background:var(--surface);color:var(--text);user-select:all}
[data-reason='missing anchor'] .preview dd:first-of-type code{background:var(--error);color:var(--red)}
.preview dd:last-child code{background:var(--soft);color:var(--ink)}
[data-reason='possible section move'] .preview{display:grid;grid-template-columns:1fr 1fr;column-gap:18px}
[data-reason='possible section move'] .preview dt{grid-row:1}
.route{display:grid;grid-template-columns:1fr 1fr;gap:12px 72px;align-items:center;
  padding:20px 24px;margin:0;background:radial-gradient(#8295af26 1px,transparent 1px) 0 0 / 16px 16px,#101b2d}
.route div{position:relative;min-width:0;border-radius:10px;background:#1a2940;color:#dae8fa;
  padding:12px 16px;border:1px solid #526988;display:flex;align-items:center;justify-content:space-between;
  gap:8px;flex-wrap:wrap}
.route div:first-child{grid-row:1 / 3}
.route div:nth-child(2){background:#352825;color:#ffc095;border-color:#b8754e}
.route div:last-child{background:#103634;color:#8af2d4;border-color:#37967f}
.route div+div::before{content:"";position:absolute;right:100%;width:36px;height:calc(50% + 7px);
  border-left:2px solid currentColor}
@media(min-width:621px){
  .route div:nth-child(2)::before{top:50%;border-top:2px dashed;border-top-left-radius:12px;border-left-style:dashed}
  .route div:last-child::before{bottom:50%;border-bottom:2px solid;border-bottom-left-radius:12px}
  .route div:first-child::after{content:"";position:absolute;left:100%;width:37px;border-top:2px solid #a8bdd9}
}
.route dt{font-size:14px}.route dd{margin:0;font:700 16px/1.5 ui-monospace,monospace}
details p{margin:0;padding:16px 22px;background:var(--well);border-radius:0 0 12px 12px}
#results-nav:not([hidden]){display:flex;gap:12px;align-items:center;flex-wrap:wrap;margin-bottom:16px}
#results-nav button{padding:6px 12px}
#results-nav button:disabled{background:var(--well);color:var(--muted);cursor:default}
#status,footer,.scope{color:var(--muted);font-size:14px}footer{margin-top:28px}
#feedback{margin:18px 0;background:var(--surface)}
#feedback summary{font-size:15px;color:var(--accent);padding:12px 16px}
#feedback label{display:block;color:var(--muted);font-size:14px;padding:0 16px 16px}
#select-counts,.select-destination,.share-finding,#share button{padding:8px 14px;font-size:14px}
#select-counts{margin:0 16px 16px}
.share-finding{display:block;margin-top:12px}
.share-finding,#close-share{color:var(--accent);background:var(--surface)}
#share{width:min(620px,92%);padding:clamp(16px,4vw,26px);border:1px solid var(--control);
  border-radius:16px;color:var(--text);background:var(--surface);box-shadow:0 20px 70px #0004}
#share:not([open]){display:none}
#share::backdrop{background:#071222b3}
#share h2{margin:0 0 8px}
#share p{margin:0;color:var(--muted);font-size:14px}
#share .actions{margin-top:16px;display:flex;gap:10px;flex-wrap:wrap;align-items:center}
#close-share{margin-left:auto}
.select-destination{margin:8px 10px 0 0}
.preview small{color:var(--muted)}
.index-note summary{padding:12px 16px;font-size:15px}
.index-note p{font-size:15px}
.index-note code{display:inline;margin:0;color:var(--ink);font-size:inherit}
@media(scripting:none){#select-counts,.select-destination,.select-destination+small{display:none}}
#counts,#markdown{display:block;resize:vertical;margin-top:10px;padding:14px;width:100%;min-height:100px;
  border:1px solid var(--control);border-radius:8px;background:var(--well);
  font:14px/1.5 ui-monospace,monospace;color:var(--text)}
@media(max-width:620px){
  .tag{display:block;width:fit-content;max-width:calc(100% - 24px);margin:4px 0}code{margin-left:0}
  #results summary{position:relative;list-style:none}
  #results summary::-webkit-details-marker{display:none}
  #results summary::after{content:"";position:absolute;right:21px;top:27px;width:8px;height:8px;
    border:solid var(--accent);border-width:0 2px 2px 0;transform:rotate(-45deg)}
  #results details[open] summary::after{transform:rotate(45deg)}
  .stats{font-size:12px}.brand{font-size:11px}
  .route{grid-template-columns:1fr;gap:10px;padding:14px}
  .route div:first-child{grid-row:auto}
  .route div+div{margin-left:24px}
  .route div+div::before{width:12px;height:calc(100% + 12px);bottom:50%;
    border-bottom:2px solid;border-radius:0 0 0 8px}
  .route div:nth-child(2)::before{height:calc(50% + 11px);border-style:none none dashed dashed}
  .preview{padding:14px 14px 2px}
  [data-reason='possible section move'] .preview{display:block}
}
#map{margin:32px 0;border-top:1px solid var(--line)}.flow{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:16px;align-items:start}
.flow h3,.focus label{display:block;font-size:14px;font-weight:700;margin:0 0 10px}
#map button{width:100%;text-align:left;background:var(--surface);color:var(--text);border:1px solid var(--control);
overflow-wrap:anywhere;margin-bottom:8px;font-weight:600}
#map button:hover{border-color:#096454;background:var(--soft)}
.flow small{display:block;font-weight:400;color:var(--muted);margin-top:4px}
.focus{padding:18px;background:#123f40;color:white;border-radius:14px}
#page{width:100%;color:var(--text)}#page-matches{position:relative;max-height:220px;overflow:auto;margin:8px 0;padding:4px;
background:var(--well);color:var(--text);border-radius:10px}#page-matches button{margin-bottom:4px}#page-matches button:last-child{margin-bottom:0}
#page-matches button[aria-selected=true]{color:white;background:#086752;border-color:#096454}
#page-help{display:block;margin-top:8px;color:#c3ebe3}
#impact{margin:12px 0 0;font-size:15px}.quickstart{padding:16px 22px;background:var(--soft);border-radius:12px}
.quickstart h2{margin-top:0}.quickstart h3{font-size:16px;margin:18px 0 4px}.quickstart ol{margin-bottom:0}
.quickstart code{display:block;margin:4px 0 10px;padding:8px;background:var(--surface);border-radius:6px;overflow-wrap:anywhere}
.links{height:clamp(240px,38vh,420px);overflow:auto;scrollbar-gutter:stable;padding:5px;
border-radius:12px;background:var(--well);overflow-anchor:none}
#map .pager{display:flex;align-items:center;justify-content:space-between;margin:6px 0;font-size:13px}
#map .pager button{width:auto;padding:5px 12px;margin:0}
#map button:disabled{opacity:.55;cursor:default}
.flow .focus button{margin:0;text-align:center;padding:7px}
#unlinked{margin-top:16px;padding:0 16px 8px}
#unlinked summary{padding:12px 0}#unlinked p{padding:0;margin:0 0 12px;background:var(--surface)}
#unlinked-list{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,200px),1fr));column-gap:8px}
#impact{min-height:3.2em}
.caption{color:var(--muted);font-size:14px}
@media(max-width:700px){.flow{grid-template-columns:minmax(0,1fr)}.focus{grid-row:1}.links{height:200px}}
$extra_style</style></head><body><main>
<header><div class="brand">
<svg aria-hidden="true" width="26" height="26" viewBox="0 0 32 32" fill="none" stroke="currentColor" stroke-width="2.5">
<path d="M6 9v14m0-3C6 10 25 20 25 9"/><circle cx="6" cy="5" r="3.5"/>
<circle cx="6" cy="27" r="3.5"/><circle cx="25" cy="5" r="3.5"/></svg>
Codex OSS Starter · $mode</div><h1>$title</h1>
<div class="stats">$stats</div></header>
$body
<footer>Offline snapshot · Local links and anchors only. Review paths and targets before sharing this file.</footer>
</main></body></html>"""


SCRIPT = r"""
<template id="share-button"><button type="button" class="share-finding"
 aria-haspopup="dialog" aria-controls="share">Share this finding</button></template>
<dialog id="share" aria-labelledby="share-title" aria-describedby="share-note">
<h2 id="share-title">Share one finding</h2>
<p id="share-note">Check paths and link targets for private details before sharing.
For totals without filenames, use <b>Share counts only</b> instead.</p>
<textarea id="markdown" aria-label="Markdown for this finding" rows="12" readonly></textarea>
<div class="actions"><button type="button" id="select-markdown" aria-controls="markdown">Select Markdown</button>
<p>Ctrl+C or ⌘C to copy</p><button type="button" id="close-share">Close</button></div>
</dialog>
<script>
const results = document.getElementById('results');
function findingLocation({location, source, position}) {
  return (location || source) + (position ? ' (link ' + position + ')' : '');
}
const rows = Array.from(results.children, element => {
  const data = element.querySelector('summary').dataset;
  return {
    element, reason: element.dataset.reason,
    location: data.location?.toLowerCase(),
    linkLocation: data.position ? findingLocation(data).toLowerCase() : null,
    preview: element.dataset.preview === 'true',
    // Index closed previews once. Keep search terms inside one field and skip generic advice.
    searchable: Array.from(element.querySelectorAll('summary, .preview code'), field => field.textContent)
      .join('\n').toLowerCase()
  };
});
const search = document.querySelector('input'), category = document.querySelector('select');
if (rows.some(row => row.linkLocation)) {
  const tip = document.createElement('p');
  tip.className = 'scope';
  tip.id = 'link-search-tip';
  tip.textContent = 'Paste file:line (link 2) for one link or file:line for all findings on that line.';
  search.form.before(tip);
  search.setAttribute('aria-describedby', tip.id);
}
const repairable = document.getElementById('repairable');
const nav = document.getElementById('results-nav');
const previous = document.getElementById('previous-results');
const more = document.getElementById('next-results');
const share = document.getElementById('share');
const markdown = document.getElementById('markdown');
const shareButton = document.getElementById('share-button');
const pageSize = 25;
let filtered = rows, start = 0;
function showResults(offset) {
  start = offset;
  const end = Math.min(start + pageSize, filtered.length);
  const batch = filtered.slice(start, end);
  // Add controls once, only for rows a reviewer visits.
  if (share.showModal) {
    for (const {element} of batch) {
      const hint = element.querySelector('.hint:only-child');
      if (hint) hint.after(shareButton.content.cloneNode(true));
    }
  }
  results.replaceChildren(...batch.map(row => row.element));
  previous.disabled = !start;
  more.disabled = end === filtered.length;
  nav.hidden = filtered.length <= pageSize;
  document.getElementById('range').textContent = (start + 1) + '–' + end + ' of ' + filtered.length;
  document.getElementById('status').textContent = filtered.length ?
    filtered.length + ' of ' + rows.length + (rows.length === 1 ?
      ' finding. Select the row to toggle details.' : ' findings. Expand a row for guidance.') :
    'No matches. Clear the filters to see all findings.';
}
function filterRows() {
  const query = search.value.trim().toLowerCase();
  const reason = category.value;
  filtered = !reason && !query && !repairable?.checked ? rows : rows.filter(row =>
    (!reason || row.reason === reason) &&
    (row.location === query || row.linkLocation === query || row.searchable.includes(query)) &&
    (!repairable?.checked || row.preview));
  showResults(0);
}
previous.onclick = () => showResults(start - pageSize);
more.onclick = () => showResults(start + pageSize);
function findingMarkdown(row) {
  const summary = row.querySelector('summary');
  const lines = [findingLocation(summary.dataset)];
  const target = summary.querySelector('code');
  if (target) lines.push('Target: ' + target.textContent);
  // Only include marked destinations and line evidence, never heading text or button labels.
  for (const term of row.querySelectorAll('.preview dt[data-share], .route dt')) {
    const field = term.nextElementSibling;
    lines.push(term.textContent + ': ' + (field.querySelector('code') || field).textContent);
  }
  const text = lines.join('\n');
  // A filename or target can itself contain a Markdown fence.
  let fence = '```';
  for (const run of text.matchAll(/`{3,}/g)) {
    if (run[0].length >= fence.length) fence = run[0] + '`';
  }
  const title = results.hasAttribute('data-demo') ? 'Synthetic demo' : 'Documentation review';
  return ['**' + title + ' · ' + row.dataset.reason + '**', '',
          fence + 'text', text, fence, '', row.querySelector('.hint').textContent].join('\n');
}
document.getElementById('select-markdown').onclick = () => {
  markdown.focus();
  markdown.select();
};
document.getElementById('close-share').onclick = () => share.close();
results.addEventListener('click', event => {
  if (event.target.matches('.share-finding')) {
    markdown.value = findingMarkdown(event.target.closest('details'));
    event.target.focus();
    share.showModal();
    markdown.setSelectionRange(0, 0);
    markdown.scrollTop = 0;
  }
  if (event.target.matches('.select-destination')) {
    event.target.focus();
    window.getSelection().selectAllChildren(event.target.previousElementSibling);
  }
});
search.addEventListener('input', filterRows);
category.addEventListener('change', filterRows);
repairable?.addEventListener('change', filterRows);
document.getElementById('reset-findings').addEventListener('click', () => {
  search.value = category.value = '';
  if (repairable) repairable.checked = false;
  filterRows();
  search.focus();
});
filterRows();
</script>"""


MAP = """
<section id="map" aria-labelledby="map-title">
<h2 id="map-title">Page connections</h2>
<p>Choose a page or follow a connection. Line numbers refer to the page containing the link.</p>
<noscript>Enable JavaScript to explore the map.</noscript>
<div class="flow">
<div><h3>Links from</h3><div id="incoming" class="links" role="group" aria-label="Links from"></div>
<div class="pager" id="incoming-pager">
<button type="button" aria-label="Previous incoming links">‹</button>
<span role="status"></span>
<button type="button" aria-label="Next incoming links">›</button></div></div>
<div class="focus"><label for="page">Find or select a page</label>
<input id="page" type="text" role="combobox" autocomplete="off" spellcheck="false"
aria-controls="page-matches" aria-expanded="false" aria-autocomplete="list"
aria-describedby="page-help" placeholder="Type a filename">
<div id="page-matches" role="listbox" aria-label="Matching pages" hidden></div>
<small id="page-help">↑ ↓ to browse · Enter to open · Esc to cancel</small>
<p id="impact" role="status"></p>
<button type="button" id="back" disabled>← Back</button></div>
<div><h3>Links to</h3><div id="outgoing" class="links" role="group" aria-label="Links to"></div>
<div class="pager" id="outgoing-pager">
<button type="button" aria-label="Previous outgoing links">‹</button>
<span role="status"></span>
<button type="button" aria-label="Next outgoing links">›</button></div></div>
</div>
<details id="unlinked" hidden>
<summary>Pages with no incoming links (<span id="unlinked-count"></span>)</summary>
<p>These pages may be entry points or linked from outside this scan. Select one to inspect its outgoing links.</p>
<div id="unlinked-list"></div>
<div class="pager" id="unlinked-pager">
<button type="button" aria-label="Previous pages with no incoming links">‹</button>
<span role="status"></span>
<button type="button" aria-label="Next pages with no incoming links">›</button></div>
</details>
<p class="caption">Direct Markdown links only. “Unscanned” can mean a missing or excluded page. Check findings for details.</p>
</section>
<script type="application/json" id="network">DATA</script>
<script>
(() => {
  const byId = id => document.getElementById(id);
  const {pages, links} = JSON.parse(byId('network').textContent);
  const scanned = new Set(pages);
  const nodes = new Map();
  function node(name) {
    if (!nodes.has(name)) nodes.set(name, {incoming:new Map(), outgoing:new Map()});
    return nodes.get(name);
  }
  function add(group, name, line) {
    if (!group.has(name)) group.set(name, new Set());
    group.get(name).add(line);
  }
  pages.forEach(node);
  for (const [from,to,line] of links) {
    add(node(from).outgoing, to, line);
    add(node(to).incoming, from, line);
  }
  const picker = byId('page');
  const matches = byId('page-matches');
  const help = byId('page-help');
  const defaultHelp = help.textContent;
  const names = [...nodes.keys()].sort();
  const unlinked = [];
  let first = pages[0];
  for (const name of names) {
    if (!scanned.has(name)) continue;
    if (!node(name).incoming.size) unlinked.push(name);
    if (node(name).incoming.size > node(first).incoming.size) first = name;
  }
  const limit = 20;
  const matchLimit = 20;
  const entries = new WeakMap();
  const trail = [];
  let current;
  let pageResults = [];
  let active = -1;
  function closeMatches() {
    active = -1;
    picker.removeAttribute('aria-activedescendant');
    pageResults = [];
    matches.replaceChildren();
    matches.hidden = true;
    picker.setAttribute('aria-expanded', 'false');
    help.textContent = defaultHelp;
  }
  function findPages(query) {
    const value = query.toLowerCase();
    const prefixes = [], others = [];
    for (const name of names) {
      const lower = name.toLowerCase();
      if (lower.startsWith(value)) {
        prefixes.push(name);
        if (prefixes.length > matchLimit) {
          return {pages:prefixes.slice(0, matchLimit), truncated:true};
        }
      } else if (others.length <= matchLimit && lower.includes(value)) {
        others.push(name);
      }
    }
    const found = prefixes.concat(others);
    return {pages:found.slice(0, matchLimit), truncated:found.length > matchLimit};
  }
  function cancelSearch() {
    picker.value = current.name;
    closeMatches();
  }
  function moveSelection(step) {
    if (active !== -1) matches.children[active].setAttribute('aria-selected', 'false');
    if (active === -1 && step < 0) active = pageResults.length;
    active = Math.max(0, Math.min(active + step, pageResults.length - 1));
    const option = matches.children[active];
    option.setAttribute('aria-selected', 'true');
    picker.setAttribute('aria-activedescendant', option.id);
    // Scroll just the results, keeping the surrounding report in place.
    const bottom = option.offsetTop + option.offsetHeight;
    if (option.offsetTop < matches.scrollTop) matches.scrollTop = option.offsetTop;
    else if (bottom > matches.scrollTop + matches.clientHeight) matches.scrollTop = bottom - matches.clientHeight;
  }
  function searchPages(browse = false) {
    closeMatches();
    const query = nodes.has(picker.value) ? picker.value : picker.value.trim();
    if (!browse && picker.value === current.name) return;
    const found = findPages(browse ? '' : query);
    pageResults = found.pages;
    if (found.truncated) help.textContent = 'Showing first 20 matches · keep typing to narrow';
    const fragment = document.createDocumentFragment();
    if (!pageResults.length) fragment.append('No matching pages');
    for (const [index, name] of pageResults.entries()) {
      const button = document.createElement('button');
      button.type = 'button';
      button.id = 'match-' + index;
      button.tabIndex = -1;
      button.setAttribute('role', 'option');
      button.setAttribute('aria-selected', 'false');
      button.textContent = name;
      button.onclick = () => {
        visit(name);
        picker.focus({preventScroll:true});
      };
      fragment.append(button);
    }
    matches.replaceChildren(fragment);
    matches.hidden = false;
    matches.scrollTop = 0;
    picker.setAttribute('aria-expanded', 'true');
  }
  function updatePager(id, size, offset, turn) {
    const [prev, counter, next] = byId(id + '-pager').children;
    const end = Math.min(offset + limit, size);
    prev.disabled = offset === 0;
    next.disabled = end === size;
    counter.textContent = size ? (offset + 1) + '–' + end + ' of ' + size : '0 links';
    prev.onclick = () => turn(offset - limit);
    next.onclick = () => turn(offset + limit);
    return end;
  }
  function showUnlinked(offset) {
    const end = updatePager('unlinked', unlinked.length, offset, showUnlinked);
    const buttons = unlinked.slice(offset, end).map(name => {
      const button = document.createElement('button');
      button.type = 'button';
      button.textContent = name;
      button.onclick = () => {
        visit(name);
        picker.focus();
      };
      return button;
    });
    byId('unlinked-list').replaceChildren(...buttons);
  }
  const unlinkedPanel = byId('unlinked');
  unlinkedPanel.hidden = !unlinked.length;
  byId('unlinked-count').textContent = unlinked.length;
  unlinkedPanel.ontoggle = () => {
    if (unlinkedPanel.open && !byId('unlinked-list').childElementCount) showUnlinked(0);
  };
  function column(id, group, offset, scroll) {
    const panel = byId(id);
    const end = updatePager(id, group.size, offset, turn);
    function turn(start) {
      current[id] = start;
      column(id, group, start, 0);
    }
    const fragment = document.createDocumentFragment();
    if (!group.size) fragment.append('No direct links');
    if (!entries.has(group)) entries.set(group, [...group]);
    for (const [name, lines] of entries.get(group).slice(offset, end)) {
      const button = document.createElement('button');
      button.type = 'button';
      button.textContent = name;
      const info = document.createElement('small');
      info.textContent = (scanned.has(name) ? '' : 'Unscanned · ') +
        (lines.size === 1 ? 'Line ' : 'Lines ') + [...lines].join(', ');
      button.append(info);
      button.onclick = () => {
        visit(name);
        picker.focus({preventScroll:true});
      };
      fragment.append(button);
    }
    panel.replaceChildren(fragment);
    panel.scrollTop = scroll;
  }
  function visit(name) {
    if (current) {
      if (current.name === name) return cancelSearch();
      current.left = byId('incoming').scrollTop;
      current.right = byId('outgoing').scrollTop;
      trail.push(current);
    }
    show({name, incoming:0, outgoing:0, left:0, right:0});
  }
  function show(state) {
    current = state;
    const name = state.name;
    picker.value = name;
    closeMatches();
    byId('back').disabled = !trail.length;
    const {incoming, outgoing} = node(name);
    byId('impact').textContent = (scanned.has(name) ? '' : 'Unscanned · ') +
      incoming.size + (incoming.size === 1 ? ' page links here' : ' pages link here');
    column('incoming', incoming, state.incoming, state.left);
    column('outgoing', outgoing, state.outgoing, state.right);
  }
  picker.oninput = () => searchPages();
  picker.onfocus = () => picker.select();
  picker.onkeydown = event => {
    if (event.isComposing) return;
    if (event.key === 'Escape') {
      event.preventDefault();
      cancelSearch();
    } else if (event.key === 'Tab') {
      cancelSearch();
    } else if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      if (matches.hidden) searchPages(true);
      if (!pageResults.length) return;
      event.preventDefault();
      moveSelection(event.key === 'ArrowDown' ? 1 : -1);
    } else if (event.key === 'Enter') {
      const fallback = nodes.has(picker.value) ? picker.value : picker.value.trim() && pageResults[0];
      const chosen = active === -1 ? fallback : pageResults[active];
      if (chosen) {
        event.preventDefault();
        visit(chosen);
      }
    }
  };
  document.addEventListener('click', event => {
    if (event.target !== picker && !matches.contains(event.target) && !matches.hidden) {
      cancelSearch();
    }
  });
  byId('back').onclick = () => {
    if (trail.length) show(trail.pop());
    picker.focus({preventScroll:true});
  };
  visit(first);
})();
</script>"""


def numbered_ids(counts):
    """Group eligible IDs by number count, then by the exact numbers in order."""
    groups = {}
    for key in counts:
        if 0 < len(key) <= 128:
            numbers = tuple(re.findall(r"\d+", key))
            groups.setdefault(len(numbers), {}).setdefault(numbers, []).append(key)
    return groups


def suggested_id(fragment, counts, *, groups=None):
    """Conservative spelling hint. A matching ID does not prove the reader's intent."""
    if not 3 <= len(fragment) <= 128:
        return None
    numbers = tuple(re.findall(r"\d+", fragment))
    if numbers:
        if groups is None:
            groups = numbered_ids(counts)
        same = groups.get(len(numbers), {}).get(numbers)
        if not same:
            return None  # compatible_slug requires an exact sequence of numbers.
        # Retain possible ties with extra or missing numbers, such as a
        # duplicate heading suffix. Only exclude different versions.
        other = (key for size, group in groups.items() if size != len(numbers)
                 for keys in group.values() for key in keys)
        candidates = chain(same, other)
    else:
        candidates = (key for key in counts if 0 < len(key) <= 128)

    best = get_close_matches(fragment, candidates, n=2, cutoff=0.60)
    if not best or counts[best[0]] != 1:
        return None
    scores = [SequenceMatcher(None, key, fragment).ratio() for key in best]
    if scores[0] < 0.70 or (len(scores) == 2 and scores[0] - scores[1] < 0.10):
        return None
    candidate = best[0]
    return candidate if compatible_slug(fragment, candidate, scores[0]) else None


def scan_report(root, include_map, previews=None):
    matches = {}
    groups = {}

    def preview(item, dest, fragment, counts):
        key = (dest, fragment)
        if key not in matches:
            if dest not in groups and 3 <= len(fragment) <= 128 and re.search(r"\d", fragment):
                groups[dest] = numbered_ids(counts)
            matches[key] = suggested_id(fragment, counts, groups=groups.get(dest))
        replacement = matches[key]
        if replacement:
            address = lookup_url(item.target).partition("#")[0]
            target = copyable_destination(address + "#" + quote(replacement, safe=""))
            if target is None:
                return
            section = getattr(counts, "heading_sections", {}).get(replacement)
            previews[item] = RepairPreview(
                target,
                section.title if section else None,
                section.line if section else None,
            )

    observe = preview if previews is not None else None
    if not include_map:
        return (*scan(root, anchors=True, on_missing_anchor=observe), None)
    root = root.resolve()
    pages, links = [], []
    destinations = {}

    def record(source, line, target, dest, fragment):
        if dest.suffix.lower() != ".md":
            return
        # Classify each spelling once for the map. The scanner still checks
        # every link, including repeated destinations and symlink components.
        key = str(dest)
        if key not in destinations:
            path = dest.relative_to(root).as_posix()
            destinations[key] = None if dest.is_dir() else display_text(path)
        page = destinations[key]
        source = display_text(source)
        if page is not None and page != source:
            links.append((source, page, line))

    count, findings = scan(root, anchors=True, on_reference=record,
                           on_document=lambda path: pages.append(display_text(path)),
                           on_missing_anchor=observe)
    return count, findings, {"pages": pages, "links": links} if pages else None


def detail(source, line, reason, target, hint, extra="", *, repair=False, position=None, expanded=False):
    label = escape(reason)
    filename = escape(display_text(source))
    lookup = f' data-location="{filename}:{line}"' if line else f' data-source="{filename}"'
    location = filename + (f" · line {line}" if line else "")
    if position is not None:
        location += f" · link {position:d}"
        lookup += f' data-position="{position:d}"'
    address = f"\n<code>{escape(display_text(target))}</code>" if target else ""
    state = " open" if expanded else ""
    return (f'<details data-reason="{label}" data-preview="{str(repair).lower()}"{state}>'
            f'<summary{lookup}><span class="tag">{label}</span> '
            f'{location}{address}</summary>{extra}<p><span class="hint">{escape(hint)}</span></p></details>')


def destination_field(label, target):
    """Select just the proposed address, without writing to the clipboard."""
    return (f'<dt data-share>{label}</dt><dd><code>{escape(display_text(target))}</code>'
            '<button type="button" class="select-destination">Select destination</button>'
            '<small>Ctrl+C or ⌘C to copy</small></dd>')


def finding_row(item, previews):
    hint = HINTS.get(item.reason, "Check access to this source and rescan the folder.")
    diff = ""
    if previews is not None and item.reason == "missing anchor":
        candidate = previews.get(item)
        if candidate:
            current = escape(display_text(item.target))
            diff = (f'<dl class="preview"><dt>Current destination</dt><dd><code>{current}</code></dd>'
                    + (f'<dt>Matching heading</dt><dd><code>{escape(candidate.heading)} · '
                       f'line {candidate.line}</code></dd>' if candidate.heading else '')
                    + destination_field("Suggested destination", candidate.destination) + '</dl>')
            hint = "This heading ID occurs once on the page. Verify its text before replacing the destination."
        else:
            hint = "No clear replacement. Check the rendered heading or investigate a move with diagnose."
    return detail(item.source, item.line, item.reason, item.target, hint, diff, repair=bool(diff))


def results_panel(kinds, rows, *, repairs=False, demo=False):
    options = "".join(f'<option value="{escape(k)}">{escape(k)} ({n})</option>'
                      for k, n in sorted(kinds.items()))
    repair_filter = ('<label class="check"><input type="checkbox" id="repairable">'
                     'Suggested repairs only</label>' if repairs else '')
    return f"""<h2>Explore findings</h2>
<form onsubmit="return false">
<input type="search" aria-label="Search findings by file, file:line, target or suggestion"
 placeholder="File, file:line, target or suggestion">
<select aria-label="Filter by issue"><option value="">All issue types</option>{options}</select>
{repair_filter}<button type="button" id="reset-findings">Reset</button></form>
<p id="status" role="status">Expand a row for repair guidance.</p>
<nav id="results-nav" aria-label="Findings pages" hidden>
<button type="button" id="previous-results">Previous</button>
<span role="status" id="range"></span>
<button type="button" id="next-results">Next</button></nav>
<div id="results"{' data-demo' if demo else ''}>
""" + "\n".join(rows) + "</div>" + SCRIPT


def report_page(mode, stats, body, *, title="Documentation review", scripts=True, extra_style=""):
    cards = "".join(f"<div><strong>{value}</strong>{escape(label)}</div>" for label, value in stats)
    return Template(PAGE).substitute(mode=escape(mode), stats=cards, body=body, title=escape(title),
                                     scripts="'unsafe-inline'" if scripts else "'none'", extra_style=extra_style)


def feedback_panel(mode, stats, kinds, *, comparison=False):
    """Build from aggregate counts only. Never redact or copy raw finding strings."""
    allowed = HINTS.keys() | {"unreadable file", "unreadable directory", "expected Markdown file"}
    totals = Counter()
    for kind, count in kinds.items():
        totals[kind if kind in allowed else "other"] += count
    lines = ["Codex OSS Starter · " + mode]
    lines.extend(f"{label}: {count:d}" for label, count in stats)
    if totals:
        lines.append("New problems by type" if comparison else "Findings by type")
        lines.extend(f"- {kind}: {count:d}" for kind, count in sorted(totals.items()))
    snippet = escape("\n".join(lines))
    return f"""<details id="feedback"><summary>Share counts only</summary>
<label><span id="counts-note">Full report, regardless of filters. Check the counts before copying.
The rest of this file may contain private paths and targets.</span>
<textarea id="counts" aria-label="Full report counts" aria-describedby="counts-note" readonly
 rows="{min(10, len(lines))}">{snippet}</textarea></label>
<button type="button" id="select-counts" aria-controls="counts"
 onclick="const box=document.getElementById('counts'); box.focus(); box.select()">Select counts</button></details>"""


def render(count, findings, demo=False, network=None, previews=None):
    kinds = Counter(item.reason for item in findings)
    if findings:
        body = results_panel(kinds,
                             (finding_row(item, previews) for item in findings),
                             repairs=previews and any(previews.values()), demo=demo)
    elif count:
        body = "<h2>No local link or anchor problems found</h2>"
    else:
        body = "<h2>No Markdown files found</h2><p>Check the folder and scan again.</p>"
    if network:
        # Keep filenames out of executable JS and prevent closing the JSON element.
        data = json.dumps(network, ensure_ascii=True).replace("<", "\\u003c")
        if findings:
            body = '<p><a href="#map">Jump to page connections ↓</a></p>' + body
        body += MAP.replace("DATA", data)
    if demo:
        scan_args = "dashboard ../my-project --preview --map --output repairs.html"
        body = ("<section class=\"quickstart\"><h2>Try this offline demo</h2><ol>"
                "<li>Search for <b>README</b>.</li>"
                "<li>Expand the result to compare its current and suggested destinations.</li>"
                "<li>Clear the search, then use Page connections to follow links between sample pages.</li>"
                "</ol><h3>Next: scan your project</h3>"
                "<p>Choose one command. Replace <b>../my-project</b> with your project path "
                "and use a new output filename. The scan stays offline and leaves your project unchanged.</p>"
                f"From the source folder<code>python . {scan_args}</code>"
                f"Beside the portable file<code>python docs.pyz {scan_args}</code>"
                "<a href=\"https://github.com/DioExodus99/codex-oss-starter/blob/main/TRY.md\" "
                "rel=\"noreferrer\">Get the reviewer on GitHub</a></section>" + body)
    stats = [("Markdown files", count), ("Findings", len(findings)),
             ("Affected sources", len({item.source for item in findings}))]
    mode = "Synthetic demo" if demo else "Local scan"
    return report_page(mode, stats, feedback_panel(mode, stats, kinds) + body)


MOVE = "possible section move"


def change_row(item, *, expanded=False):
    if "suggested_target" in item:
        proposed = destination_field("Identical file at a new path", item["suggested_target"])
        extra = f'<dl class="preview">{proposed}</dl>'
        return detail(item["source"], item["line"], item["reason"], item["target"],
                      "Check the new location before updating this link.", extra, repair=True)
    if "suggested_anchor" not in item:
        return finding_row(Finding(**item), None)

    from review_docs import BOOKMARK_SOURCE

    evidence = item.get("evidence")
    document = escape(display_text(item["document"]))
    anchor = item["suggested_anchor"]
    # Bookmarks live outside the project. A conflicting marker may need to move
    # with its instructions instead of changing links to point at another marker.
    conflict = evidence and evidence["match"] in ("marker_conflict", "heading_marker_conflict")
    target = None
    if item["source"] != BOOKMARK_SOURCE and not conflict:
        # Keep generated slugs readable and searchable even in non-Latin scripts.
        address = lookup_url(item["target"]).partition("#")[0]
        target = copyable_destination(address + "#" + anchor)
    field = (destination_field("Suggested destination", target) if target else
             f'<dt data-share>Anchor to review</dt><dd><code>#{escape(display_text(anchor))}</code></dd>')
    extra = f'<dl class="preview"><dt data-share>Destination document</dt><dd><code>{document}</code></dd>{field}</dl>'
    hint = "The link still resolves. Check which section the reader needs."
    if evidence:
        steps = (("Before the edit", "before_line"), ("Now opens", "landing_line"),
                 ("Check instead", "matched_line"))
        extra += '<dl class="route">' + "".join(
            f'<div><dt>{label}</dt><dd>Line {evidence[key]}</dd></div>' for label, key in steps
        ) + '</dl>'
        match = evidence["match"]
        if match == "marker_conflict":
            hint = ("The marker stayed behind when its instructions moved. "
                    "Check whether to move the marker to keep existing bookmarks working.")
        elif match == "heading_marker_conflict":
            hint = ("The marker and its original text disagree. "
                    "Check the heading above the original instructions before updating this link.")
        elif match == "explicit_anchor":
            hint = "A unique named anchor moved with the section. Verify the instructions before linking to it."
        elif match == "unchanged_lines":
            hint = f"The sections share {evidence['matched_lines']} unchanged lines. Check the edited text."
        else:
            hint = "The original section text matches the suggested location. Verify the reader’s intent."
    else:
        hint += " Run again with --explain to see the heading lines."
    return detail(item["source"], item["line"], MOVE, item["target"], hint, extra,
                  position=item.get("link_position"), repair=True, expanded=expanded)


def render_review(result, *, demo=False):
    """Present the comparison already made by review_docs or review_git, without a rescan."""
    problems, moves = result["introduced"], result["possible_retargets"]
    stats = [("New problems", len(problems)), ("Possible moves", len(moves)),
             ("No longer reported", result["no_longer_reported"])]
    mode = "Synthetic demo" if demo else "Folder comparison"
    feedback_mode = mode
    if "base_commit" in result:
        feedback_mode = "Staged comparison" if result.get("head_kind") == "index" else "Git comparison"
        old = "Empty tree" if result.get("base_kind") == "empty" else result["base_commit"][:12]
        new = "Staged changes" if result.get("head_kind") == "index" else result["head_commit"][:12]
        mode = f"{old} → {new}"
    body = (f'<p class="scope">Markdown files before the change <b>{result["before_files"]}</b> · '
            f'After <b>{result["after_files"]}</b> · '
            f'Total problems after the change <b>{result["current_problems"]}</b>')
    totals = stats + [("Total problems after the change", result["current_problems"])]
    if "bookmark_count" in result:
        body += f' · Saved bookmarks checked <b>{result["bookmark_count"]}</b>'
        totals.append(("Saved bookmarks checked", result["bookmark_count"]))
    kinds = Counter(item["reason"] for item in problems)
    body += "</p>"
    if demo:
        body += """<section class="quickstart"><h2>Which Setup opens now?</h2>
<p>A server link now opens client instructions. The server’s named marker moved with its text.
The demo checked the suggested repair in temporary files. This report shows the original warning.</p>
<p>Find <b>index.md:1</b> below. Follow the solid line to <b>Check instead</b>.
Choose <b>Share this finding</b> to preview a comment with JavaScript enabled.</p></section>"""
    body += feedback_panel(feedback_mode, totals, kinds, comparison=True)
    if result.get("head_kind") == "index":
        body += """<details class="index-note"><summary>Staged snapshot · Why is my fix missing?</summary>
<p>This report reads the Git index. It skips unstaged edits and untracked files.
In the reviewed checkout, use <code>git diff</code> for unstaged edits to tracked files
and <code>git diff --cached</code> for changes staged for the next commit.
Stage the intended fixes, then rerun the review with a new HTML filename.</p></details>"""
    if problems or moves:
        if moves:
            kinds[MOVE] = len(moves)
        # Keep the filtering controls useful and put a lone explanation in view.
        suggested = len(moves) + sum("suggested_target" in item for item in problems)
        single = not problems and len(moves) == 1 and bool(moves[0].get("evidence"))
        rows = (change_row(item, expanded=single) for item in chain(problems, moves))
        body += results_panel(kinds, rows, repairs=0 < suggested < len(problems) + len(moves), demo=demo)
    else:
        body += "<h2>No new problems or possible section moves</h2>"
    if result["current_problems"] > len(problems):
        body += "<p>Earlier problems still exist. This comparison lists only new problems and possible moves.</p>"
    if demo:
        body += """<details class="index-note"><summary>Try the same review on your own folders</summary>
<p>Replace <b>before/</b> and <b>after/</b> with two documentation folders.
Choose a new HTML filename. The review reads both folders offline.
A warning returns exit code 1 even when the report was saved.</p>
<p>From the source folder<br><code>python . review before/ after/ --explain --html review.html</code></p>
<p>Beside the portable file<br><code>python docs.pyz review before/ after/ --explain --html review.html</code></p>
</details>"""
    return report_page(mode, stats, body)


def sample(previews=None):
    with TemporaryDirectory() as directory:
        root = Path(directory)
        for name, content in {
            "README.md": "[Install](guide.md#install)\n[Diagram](images/setup.svg)",
            "guide.md": "## Quick install\n\n[Reference](api.md#config)",
            "api.md": '## Config\n\n<a id="config"></a>\n\n[Examples](examples.md)',
            "changes.md": "[Start](guide.md#first-steps)",
        }.items():
            (root / name).write_text(content, encoding="utf-8")
        return scan_report(root, True, previews)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", nargs="?", type=Path)
    parser.add_argument("--demo", action="store_true", help="scan temporary sample documents")
    parser.add_argument("--preview", action="store_true", help="preview likely heading fixes without editing")
    parser.add_argument("--map", action="store_true", help="include local Markdown page connections")
    parser.add_argument("--output", type=Path, required=True, help="a new .html file")
    args = parser.parse_args()
    if args.output.suffix.lower() != ".html":
        parser.error("choose a new .html file")
    if args.demo == (args.folder is not None):
        parser.error("provide either a folder or --demo")
    if not args.demo and not args.folder.is_dir():
        parser.error("expected a directory")
    previews = {} if args.preview or args.demo else None
    if args.demo:
        count, findings, network = sample(previews)
    else:
        count, findings, network = scan_report(args.folder, args.map, previews)
    page = render(count, findings, args.demo, network, previews)
    try:
        with args.output.open("x", encoding="utf-8") as handle:
            handle.write(page)
    except OSError as exc:
        parser.error(str(exc))
    print(f"Offline report: {json.dumps(str(args.output), ensure_ascii=True)}.")
    print(f"Markdown files: {count}. Findings: {len(findings)}.")
    return 0 if args.demo else int(not count or bool(findings))


if __name__ == "__main__":
    raise SystemExit(main())
