# Blueprint for gemeinsam finanziert 0.2

[Deutsch](BAUPLAN.md) · [Test data](examples.json) · [User guide](GUIDE.md) · [Integration](OPERATIONS.md)

## 1. Instructions for the developer or language model

Build an application for a trusted group that allocates shared costs according to voluntary pledges. Treat this description as the behavioural contract. Before implementation, write tests for each section using fictional people. Implement the calculation as a pure function. Enforce permissions and produce authorised views on the server. Compare results with §11. Choose any programming language, storage technology and visual design. The paths below describe the reference application. Another platform can offer equivalent actions.

Each instance has exactly one project, one group and the euro as its currency. There are no account transactions, payment confirmations, automatic deadlines, frozen final statements, notifications, identity checks or transfers between groups. Changes trigger recalculation. Other devices see the updated state on their next request. The group agrees on the timing of payment outside the app.

## 2. State and relationships

| Object | Required data and constraints |
|---|---|
| Project | Title up to 120 characters, description 3000, contact 300, information and links 2000, preferred rounding increment of 5 or 1 euro, display threshold 1–99 with default 4, shared appearance setting |
| Access record | Unique immutable ID, private link, name up to 120 characters, role, welcome completed yes/no. Two links with the same name grant independent access. |
| Item | Unique ID, public title up to 120 characters, optional target K, optional access record for one item lead, target revision starting at 0 |
| Offer | At most one record per access record and item. Pledge b and additional guarantee g. Missing values count as 0. |
| Content page | Unique ID and unique path, title up to 120 characters, content up to 5000. Use creation order for both pages and items. |

All amounts are integer cents. A missing target and a target of 0 are distinct states. A positive contribution is a calculation result and must never be stored as a new pledge. Break ties using stable IDs, never names. In the reference app the private access key also serves as the internal person ID. When implementing with accounts, use stable project-specific IDs.

## 3. Setup and access

1. If there is no administrator, direct the home page to one-time setup. Require a non-empty project title and name. Description and contact are optional. Before saving, explain that the title, items, targets and contact are public. If a setup code is configured, require a match. On error, retain all fields except the code and create nothing. Default unknown rounding settings to 5 and unreadable thresholds to 4. Otherwise clamp the threshold to 1 through 99.
2. Create the project and first administrator access record atomically. Only one concurrent setup request may succeed. Lock setup afterwards. Sign in the first administrator and mark their welcome as complete. Show their secret link once for them to save, display the public overview separately and provide a way to enter administration.
3. Personal links contain at least 128 random bits from an operating system generator. The reference paths are `/persoenlicherlink/{name}/{token}` and the short form `/z/{token}`. The readable name has no effect on permissions. A valid link replaces the current browser identity and redirects to `/`. Store access in a signed session. Signing out clears the local session. The link remains valid. Do not generate a public link directory.
4. A new access record first sees a greeting with the name, description, information, links and contact. “Go to overview” records completion against that identity across devices. The page remains available at `/ankommen`. Missing access displays an explanation with an optional contact. An unknown personal link returns 404. There is no automatic recovery of lost links. A replacement link neither inherits entries nor revokes the old link.
5. German is the default. Switch between German and English using `?lang=de` or `?lang=en`. Remember the choice in the browser. Translate messages and help too. Keep user-entered content unchanged.

## 4. Entering, changing and withdrawing offers

- **Without a target (A)** each invited person can enter, change or withdraw a pledge. There is no calculated contribution, shortfall or guarantee. Silence counts as 0. Each individual pledge remains private.
- **With a target (B)** calculate immediately. At K = 0 nobody pays, there is no celebration and no guarantee form. Retain pledges. With a positive target anyone may add a guarantee, even with a pledge of 0. Cap each person's guarantee at the target. Show the stored amount and the portion currently in use separately.
- **Transitions** are possible at any time. Increasing the target leaves stored offers unchanged. Lowering it permanently caps each guarantee at the new target. Clearing the target cancels every guarantee for this item. If the target is set again, guarantees must be entered again. Keep pledges. Changing the target increments its revision. Prompt users to re-enter information submitted from outdated target or guarantee forms.
- **Money fields** accept €0 to €1,000,000 with up to two decimal places. Never calculate with floating-point numbers. The interface uses decimal fields without thousands separators. The compatibility parser also accepts correctly grouped German and English numbers. Leaving an amount blank or entering 0 withdraws only the offer being edited. Clear both fields to withdraw completely. For targets, blank means a return to A, whereas 0 means B.
- **Errors** leave the valid state unchanged. Confirm successful changes on the correct item. Update related figures and the personal summary from the same snapshot. Reject unauthorised roles before writing. Serialise concurrent changes. For changes to the same offer field, the last valid save wins. Preserve the other field.

## 5. Allocating one round

Inputs are the amount needed D in cents, non-negative offers x per stable ID and a preferred rounding increment. Let S be the sum of offers. All roles follow the same cap.

1. D = 0 gives 0 for everyone. If S ≤ D, use each offer in full, including any fractional euros. The remaining gap is D − S. This also covers S = 0.
2. When S > D, try increments of 500, 100, 1 cent in order. If €1 rounding was selected, start at 100. For each attempt recalculate the **entire** result from the original values. Skip an increment G if D is not a multiple of G.
3. For each person calculate `q, r = divmod(D * x, S * G)` using integers. Start with `q * G`. Candidates for exactly one additional increment are people with r > 0 and `(q + 1) * G <= x`.
4. The number of missing increments is `(D - sum of starting amounts) / G`. If there are too few candidates, try the next smaller increment. Otherwise sort by descending r, breaking ties by ascending stable string ID. Give G to each of the first candidates until all missing increments have been assigned. End the round. One cent is always sufficiently precise.
5. Each round must satisfy `0 <= share <= offer` for everyone and `sum of shares = min(D,S)`. Neither administrators nor item leads absorb special remainders. Identical inputs produce identical shares regardless of input order.

Example with four IDs a through d, each offering €4 towards a cost of €15. No upward rounding is allowed in €5 increments. With €1 increments everyone starts at €3. The first three each receive an additional €1. For a cost of €15.01, the shares are €3.76, €3.75, €3.75 and €3.75.

## 6. First round

Calculate each item independently. Without a target only the sum B of pledges matters. Otherwise apply §5 with D = K and x = b. Record the shares a and L = K − Σa. There is no priority among items and no carry-over of surplus funds. The app has no global budget control. An optional compatibility parameter in the Python engine always remains unset in the product.

## 7. Second round and personal contribution

Only when L > 0 apply §5 again with D = L, x = g and the same preferred rounding increment. The upper limit for stored guarantees is K. Do **not** cap their weights at L before allocation. When L = 0 all additional shares z are 0. Each person's result is a + z. Final gap = L − Σz. The identity Σ(a + z) + final gap = K always holds. No pledge or guarantee is exceeded.

Example with a target of €300 and pledges of €200. Bea guarantees €180 and Ali €20. The €100 gap is split into €90 and €10. Guarantees of €90 and €10 would yield the same result. Guarantees of €18 and €20 leave €62 open. If Bea withdraws everything, Ali covers at most €20. If ordinary pledges rise to €300, no guarantee is needed.

## 8. Permissions and actions

| Actor | Allowed actions |
|---|---|
| Anyone without a link | Read the public overview and access notice. On a fresh instance, complete setup under §3. |
| Participant | Read their own values and protected totals, change their own pledges and guarantees, read the welcome page and additional pages. |
| Item lead | Additionally set, change and clear the target of the currently assigned item. |
| Administrator | Additionally manage all targets, create items and links, assign responsibility when creating links, edit project text and shared appearance, create, edit and delete content pages. No view of other people's individual amounts. |

When an item is reassigned, the former lead loses responsibility for that item and retains participation rights. An item lead link requires a valid item. Further administrator links grant the same administrative rights. Setup fixes the rounding increment and threshold. There is no interface for changing these settings later, deleting items, revoking links or listing issued links.

Project text uses blank lines between paragraphs and one line per piece of information or link. Link only http or https addresses and render other entries as text. Generate content page paths from the requested path or title. Convert to lowercase, replace ä/ö/ü/ß with ae/oe/ue/ss, replace runs of characters outside a–z and 0–9 with a single hyphen and trim leading and trailing hyphens. Fall back to `seite`. For collisions append -2, -3 and so on. When editing, exclude the current page from the comparison. Always treat free text as text. An unknown page returns 404 to invited people.

## 9. Disclosure and rounding of group figures

The project title, item title, target and phase are public. The access notice may include contact details. Per item, count only distinct access records with a positive pledge. Guarantees alone do not count. Below the threshold hide the total, contributor count, coverage, gap, active guarantees, percentage and celebration. Show a neutral waiting message publicly. In the personal view show it only after the viewer makes a positive pledge. People retain access to their own amounts and contribution.

Once the threshold is met, show B rounded to the nearest whole euro with halves rounded up. If a target is set, round the pledge shortfall max(0, K − B) **before** guarantees **up** to whole euros, capped at K. Displayed coverage = K minus displayed gap. Only if B < K and the exact remaining gap after round two is zero, show a separate positive note that guarantees cover the shortfall. Never display total guarantees, the final gap or a negative notice. Omit the note for zero or absent targets. Use these figures for display only, never as inputs to the allocation. For K > 0, the public percentage is 100 × displayed coverage / K rounded down. If there is no gap and K > 0, indicate success. If the displayed pledge total reaches at least 130% of the target, additionally highlight the surplus.

Public counters show the number of items, the numbers with and without targets, and the number of visibly fully covered positive targets. The public overview contains no names from access records, individual values, input fields or change timestamps. Administrators do not see lists of other people's amounts either. Operators with database access, holders of another person's link and observers of individual changes can still learn information. A threshold of 1 removes small-group protection. A single guarantee may be inferred from the note and the shortfall. Even below the threshold, personal shares can allow inferences.

## 10. Personal summary

- If at least two items have a positive pledge or guarantee from the viewer, show the sum of all their pledges and all their stored guarantees. This is their total commitment.
- Base amount = the viewer's shares across items with K > 0 and B ≥ K. Show it when positive. An item covered only with the help of guarantees still counts as open here. The base is also a snapshot.
- If the commitment or base is visible and the viewer has at least one open item with a positive potential contribution, show the count and a range of scenarios. The lower bound is the base. For the upper bound add the viewer's pledge for open items without a target and at most `min(K, b + g)` for each open item with a target. K = 0 adds nothing. Example with a €10 pledge without a target and €20 plus a €90 guarantee for a €100 item. Total commitment €120, range €0–110, current contribution on the second item €100 if nobody else pledges.

## 11. Acceptance tests

The file [examples.json](examples.json) is language-independent. Each object represents one item. Array order corresponds to stable IDs “0”, “1” and so on. Inputs are `grid` in euros, `target` in cents or null, and `pledges` and `guarantees` in cents. Expected results are `base` and `extra` per person and `gap` as the final shortfall. With no target, null indicates that no calculation takes place. Zeros are then placeholders. Also test each case in reverse input order while keeping IDs fixed.

Run an end-to-end test in separate browser profiles covering setup, invitation, first and repeated welcome visits, two items, A → B → A → B transitions, withdrawal, change of item lead and concurrent saves. With three positive pledges the group total stays hidden. Four pledges of €20 plus an active guarantee of €20 for a €100 target show 80% coverage and the note without a celebration. With a €19.99 guarantee only the note disappears. After one pledge is withdrawn, hide the coverage display. Check both languages, narrow and wide layouts, and operation without JavaScript.

## 12. Access reference

| Action | Path |
|---|---|
| Setup and personal overview | GET and POST /einrichten, GET / |
| Open a link and sign out locally | GET /persoenlicherlink/{name}/{token}, GET /z/{token}, GET /abmelden |
| Welcome and content | GET /ankommen, POST /ankommen/abschluss, GET /seite/{pfad} |
| Personal offers | POST /bereitschaft and /buergschaft with posten_id and betrag |
| Target | POST /posten/{posten_id}/ziel with betrag. Target and guarantee forms send the current revision. |
| Administration | GET /admin, POST /admin/texte, /admin/theme, /admin/posten, /admin/link, /admin/seite, /admin/seite/{id}, /admin/seite/{id}/loeschen |
| Public overview and health check | GET /uebersicht, GET /healthz |

All monetary and administrative changes run server-side. Standard forms work without JavaScript. Partial updates after personal input replace the item and summary together. Display assistance and link copying are optional conveniences. For platform-neutral integration see [Operations and integration](OPERATIONS.md).
