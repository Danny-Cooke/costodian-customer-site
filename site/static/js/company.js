// Portal version: the version of the product the firm runs, whether it is
// upgraded automatically, and what each version brought.
// How a firm charges its own clients is set up in its portal, not here.
// Saved only when everything on show is valid.

import { applyVisibility, fillValues, readValues, showErrors, showSummary } from "./form.js";
import { loadAccount } from "./account.js";
import { focusOn, pageData } from "./page.js";
import { validateFields, visibleValues } from "./validate.js";

const data = pageData();
const form = document.querySelector("[data-form]");
const summary = form.querySelector("[data-summary]");
const savedPanel = document.querySelector("[data-saved]");

const sections = data.sections;
const fields = sections.flatMap((section) => section.fields);
const groups = sections.flatMap((section) => section.groups);

const values = () => readValues(form, fields);

function refreshVisibility() {
  const entered = values();
  applyVisibility(form, fields, entered);
  applyVisibility(form, groups, entered);
  applyVisibility(form, sections, entered, "data-section");
}

form.addEventListener("input", refreshVisibility);
form.addEventListener("change", refreshVisibility);

form.addEventListener("submit", (event) => {
  event.preventDefault();
  savedPanel.hidden = true;
  const entered = values();
  const problems = showErrors(form, fields, validateFields(fields, entered, data.messages));

  showSummary(summary, problems);
  if (problems.length > 0 || !account) return;

  account.save(
    "company",
    { values: visibleValues(fields, entered) },
    () => {
      savedPanel.hidden = false;
      focusOn(savedPanel);
    },
    (messages) => showSummary(summary, messages.map((message) => ({ message }))),
  );
});

const account = await loadAccount(data).catch(() => null);
const saved = account?.state().company;

// The versions on offer are read with the account, so a new one appears without
// the site being rebuilt. A firm that has chosen none yet is offered the newest.
const versions = account?.state().versions ?? data.versions;
const versionSelect = form.querySelector(`[data-input="${CSS.escape(data.versionField)}"]`);
versionSelect.replaceChildren(
  ...versions.map((version) => {
    const option = document.createElement("option");
    option.value = version;
    option.textContent = version;
    return option;
  }),
);
versionSelect.value = versions.at(-1) ?? "";

fillValues(form, fields, saved?.values ?? {});
refreshVisibility();

// A firm that is upgraded automatically runs the newest version: ticking the
// box shows it, and the choice of an older one is not left standing.
const autoUpgrade = form.querySelector(`[data-input="${CSS.escape(data.autoUpgradeField)}"]`);
const keepNewest = () => {
  if (autoUpgrade.checked) versionSelect.value = versions.at(-1) ?? "";
};
autoUpgrade.addEventListener("change", keepNewest);
keepNewest();

// What each version on offer brought, newest first. A version tagged since
// the site was built has no notes here yet, and says so.
const notes = document.querySelector("[data-release-notes]");
notes.replaceChildren(
  ...[...versions].reverse().map((version) => {
    const release = document.createElement("article");
    release.dataset.release = version;
    const heading = document.createElement("h3");
    heading.textContent = version;
    const list = document.createElement("ul");
    list.replaceChildren(
      ...(data.releaseNotes.versions[version] ?? [data.releaseNotes.toFollow]).map((note) => {
        const item = document.createElement("li");
        item.textContent = note;
        return item;
      }),
    );
    release.replaceChildren(heading, list);
    return release;
  }),
);
