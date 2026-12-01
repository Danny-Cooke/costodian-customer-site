// Support: what firms have asked for help with, and answering them. For the
// people who run the product only; the API refuses anyone else, whatever this
// page shows.
//
// Everything a firm wrote is put on the page as text, never as markup.

import { openAccount } from "./account.js";
import { showMessage } from "./form.js";
import { focusOn, pageData } from "./page.js";

const data = pageData();
const settings = data.support;
const auth = openAccount(data).auth;
const notice = document.querySelector("[data-notice]");
const problem = document.querySelector("[data-problem]");
const rows = document.querySelector("[data-requests]");
const rowTemplate = document.querySelector("[data-request-template]");
const showClosed = document.querySelector("[data-show-closed]");
const panel = document.querySelector("[data-thread-panel]");
const title = panel.querySelector("[data-thread-title]");
const facts = panel.querySelector("[data-thread-facts]");
const thread = panel.querySelector("[data-thread]");
const messageTemplate = panel.querySelector("[data-message-template]");
const form = panel.querySelector("[data-reply]");
const words = form.querySelector("[data-words-input]");
const START_LENGTH = 90;

let requests = [];
let chosen = null;

const sameRequest = (one, other) => one.account === other.account && one.request === other.request;
const isOpen = (request) => request.status === settings.statuses.open;
const firmOf = (request) => request.firm || request.uid || request.account;

function when(element, moment) {
  const at = new Date(moment);
  element.dateTime = moment;
  element.textContent = Number.isNaN(at.getTime()) ? "" : at.toLocaleString();
}

function show(state) {
  for (const element of document.querySelectorAll("[data-when]")) element.hidden = element.dataset.when !== state;
}

function failed(messages) {
  showMessage(notice, "");
  showMessage(problem, messages.join(" "));
  focusOn(problem);
}

function succeeded(message) {
  showMessage(problem, "");
  showMessage(notice, message);
  focusOn(notice);
}

async function call(method, url, body) {
  const token = await auth.token();
  if (!token) {
    window.location.assign(data.routes.signin);
    return null;
  }
  const response = await fetch(url, {
    method,
    headers: { Authorization: token, ...(body ? { "Content-Type": "application/json" } : {}) },
    body: body ? JSON.stringify(body) : undefined,
  });
  return { status: response.status, answer: await response.json().catch(() => ({})) };
}

function renderList() {
  const shown = requests.filter((request) => showClosed.checked || isOpen(request));
  rows.replaceChildren();
  for (const request of shown) {
    const row = rowTemplate.content.firstElementChild.cloneNode(true);
    const first = request.messages[0]?.words ?? "";
    row.querySelector("[data-firm]").textContent = firmOf(request);
    row.querySelector("[data-uid]").textContent = request.firm && request.uid ? request.uid : "";
    row.querySelector("[data-kind]").textContent = request.kind;
    row.querySelector("[data-status]").textContent = settings.statusLabels[request.status] ?? request.status;
    row.querySelector("[data-awaiting]").hidden = !request.awaiting;
    when(row.querySelector("[data-updated]"), request.updated_at);
    row.querySelector("[data-start]").textContent = first.length > START_LENGTH ? `${first.slice(0, START_LENGTH)}…` : first;
    row.querySelector("[data-open]").addEventListener("click", () => open(request));
    rows.append(row);
  }
  show(shown.length > 0 ? "some" : "none");
}

function fact(label, value) {
  const term = document.createElement("dt");
  const detail = document.createElement("dd");
  term.textContent = label;
  detail.textContent = value;
  facts.append(term, detail);
}

function renderThread() {
  panel.hidden = chosen === null;
  if (chosen === null) return;
  title.textContent = `${chosen.kind}: ${firmOf(chosen)}`;
  facts.replaceChildren();
  fact("Firm", chosen.firm);
  fact(data.labels.uid, chosen.uid);
  fact("Account", chosen.account);
  fact("Status", settings.statusLabels[chosen.status] ?? chosen.status);
  thread.replaceChildren();
  for (const message of chosen.messages) {
    const item = messageTemplate.content.firstElementChild.cloneNode(true);
    const fromSupport = message.from === settings.sides.support;
    item.classList.toggle("from-support", fromSupport);
    item.querySelector("[data-who]").textContent = fromSupport ? settings.sideLabels.support : message.by_name || settings.sideLabels.firm;
    when(item.querySelector("[data-at]"), message.at);
    item.querySelector("[data-words]").textContent = message.words;
    thread.append(item);
  }
  form.querySelector("[data-close]").hidden = !isOpen(chosen);
  form.querySelector("[data-send-close]").hidden = !isOpen(chosen);
  form.querySelector("[data-reopen]").hidden = isOpen(chosen);
}

function open(request) {
  chosen = request;
  words.value = "";
  renderThread();
  focusOn(title);
}

async function load() {
  show("loading");
  const result = await call("GET", data.api.support).catch(() => ({ status: 0, answer: {} }));
  if (result === null) return;
  if (result.status !== 200) {
    // Not one of the people who run the product: this page is not theirs.
    if (result.answer.error === "not_an_operator") window.location.replace(data.routes.portal);
    else failed([data.messages.support_failed]);
    show("failed");
    return;
  }
  requests = result.answer.requests ?? [];
  chosen = chosen ? (requests.find((request) => sameRequest(request, chosen)) ?? null) : null;
  renderList();
  renderThread();
}

async function reply(status, done) {
  if (chosen === null) return;
  const body = { account: chosen.account, request: chosen.request, words: words.value, ...(status ? { status } : {}) };
  const result = await call("POST", data.api.supportReplies, body).catch(() => ({ status: 0, answer: {} }));
  if (result === null) return;
  if (result.status !== 200) {
    failed(result.answer.problems ?? [data.messages.save_failed]);
    return;
  }
  const answered = result.answer.request;
  requests = requests.map((request) => (sameRequest(request, answered) ? answered : request));
  chosen = answered;
  words.value = "";
  renderList();
  renderThread();
  succeeded(done);
}

form.addEventListener("submit", (event) => {
  event.preventDefault();
  reply(null, data.messages.support_sent);
});
form.querySelector("[data-send-close]").addEventListener("click", () => reply(settings.statuses.closed, data.messages.support_closed));
form.querySelector("[data-close]").addEventListener("click", () => {
  words.value = "";
  reply(settings.statuses.closed, data.messages.support_closed);
});
form.querySelector("[data-reopen]").addEventListener("click", () => reply(settings.statuses.open, data.messages.support_reopened));
document.querySelector("[data-refresh]").addEventListener("click", load);
showClosed.addEventListener("change", renderList);

if (auth?.operator()) load();
