# Sharing costs as a group

[Deutsch](ANLEITUNG.md) · [Operations and integration](OPERATIONS.md) · [Blueprint](BLUEPRINT.md)

The app calculates your current contribution. It never collects money. Agree as a group when to read the figures and how to pay.

## Take part

1. Open your personal link and check the name in the greeting. **Keep the link private.** Anyone with it can see your contributions and change your entries. On your first visit, select **Go to overview** on the welcome page to see the items.
2. Choose **Enter a pledge** on an item. Enter the most you want to contribute in euros. Select **Save** and check the confirmation. You can change your pledge at any time. Save 0 or a blank field to withdraw it.
3. Once a target is set, you can see **Your contribution**. Choose **Add a guarantee** to offer extra support if pledges fall short. Your contribution already includes any part of your guarantee in use. To withdraw completely, save 0 for **both** amounts separately.
4. Return to the **Welcome page** for the description and contact. Switch between **English** and **Deutsch** in the header. Your choice applies to your browser. Project content stays in the language its authors used.

## Understand the figures

- **More than enough.** Four people each offer €4 for €15 of supplies. The app first tries to divide the cost proportionally using the chosen increment. It rounds down, then assigns remaining increments to the largest remainders that fit within each person's limit. Here no €5 step fits. With €1 steps, three people contribute €4 and one contributes €3. The app can use individual cents if needed. The same limit applies to administrators.
- **A shortfall.** The room costs €300. The group pledges €200. Lea guarantees €180 and Sam €20. The app splits the remaining €100 in proportion to the guarantees using the same rounding rule. Lea contributes an extra €90 and Sam €10. If Lea withdraws her guarantee, Sam covers at most €20, leaving €80 outstanding.
- **Personal overview.** When you have offers on two or more items, the summary shows your total pledge including guarantees. The subtotal for items covered by pledges alone includes only your shares of those items. A range estimates how much open items could add. Items requiring guarantees count as open here. Changes can affect all figures.
- **Public overview.** Anyone can read the project title, item titles and targets at `/uebersicht`. Rounded group totals appear for each item once enough people have made positive pledges, normally four. Guarantees do not count towards this threshold. Only pledges count towards coverage. If pledges cover €80 of €100, coverage stays at 80%. A separate note appears if guarantees cover the entire shortfall. There is no list of individual contributions. Changes in totals or a single guarantee may still allow inferences in small groups.

## Manage an item

In your personal overview, find the item assigned to you, enter its cost under **Set target** and choose **Save target**. Administrators can do this for any item. Until there is a target, the group can collect pledges. A target of €0 means nobody pays.

**Lowering a target** reduces larger guarantees to the new target. **Clearing a target** cancels all guarantees for that item. Pledges remain in place. Increasing or setting the target again does not restore reduced or cancelled guarantees.

## Set up and administer

1. Set up one project on a fresh instance. The project title and your name are required. If asked for a setup code, contact the operator. Choose €5 or €1 rounding and a threshold from 1 to 99. At 1, the first pledge is already visible. You cannot edit your name, rounding or threshold later through administration.
2. Save your **administrator link** privately as soon as it appears. Choose **Go to administration → Add item** and enter a public title without personal details. Set the target later in your overview.
3. Under **Create link**, choose one access link per person. Participants manage their own entries. For an **Item lead**, select the item. Assigning a new lead replaces the previous lead for that item. **Administrator** grants full project administration. Copy each link immediately and send it only to its intended recipient. Each new link creates a separate identity.
4. Edit **Project details** and **Appearance** for everyone. The contact is visible even without access. Under **Pages** you can create, edit or delete a programme or travel instructions. Leave the path blank to generate an address from the title. The page appears in the personal overview.

## Troubleshooting

- **Read-only page or wrong name?** Open your original personal link. If you have lost it, ask the administrator. New links do not inherit old entries.
- **No total?** It stays hidden below the threshold. In your personal view the waiting message only appears after you enter a positive pledge.
- **Not saved?** Reload the page. Check the target and your entry. Enter €0 to €1,000,000 with up to two decimal places, omitting currency symbols and thousands separators. Save each field separately.
- **Without JavaScript**, forms still work and the page reloads. Select and copy links manually. Help text appears directly on the page. Check the title before deleting a page, as the confirmation prompt may be absent.
