// Runs on every signed-in page: sends a visitor who is not signed in away,
// shows who is signed in, and handles sign out.
//
// The people who run the product are operators. An operator belongs to no firm,
// so the firm's pages are not theirs: they are sent to the support page, and
// their account is never read, because reading it is what gives a new person a
// firm. Anyone else who opens the support page is sent to their own account.

import { loadAccount, openAccount } from "./account.js";
import { pageData } from "./page.js";

const data = pageData();
const entry = data.auth.enabled ? data.routes.signin : data.routes.signup;
const forOperators = data.area === data.operators.area;
const auth = openAccount(data).auth;
const operator = auth?.operator() ?? false;

if (operator) {
  if (!forOperators) window.location.replace(data.routes[data.operators.route]);
  const name = document.querySelector("[data-user-name]");
  if (name) name.textContent = auth.email();
} else if (forOperators) {
  window.location.replace(auth?.signedIn() ? data.routes.portal : entry);
} else {
  const account = await loadAccount(data).catch(() => null);
  if (!account || !account.signedIn()) {
    window.location.replace(entry);
  } else {
    const entered = account.state().signup?.values;
    if (!entered && data.route !== data.detailsRoute) {
      // Signed in, but the firm's details were never saved: ask for them first.
      window.location.replace(data.routes[data.detailsRoute]);
    }
    const name = document.querySelector("[data-user-name]");
    const firm = document.querySelector("[data-firm-name]");
    if (name) name.textContent = entered?.[data.identity.person_name_field] ?? "";
    if (firm) firm.textContent = entered?.[data.identity.firm_name_field] ?? "";
  }
}

document.querySelector("[data-sign-out]")?.addEventListener("click", () => {
  openAccount(data).signOut(() => window.location.assign(data.routes.home));
});
