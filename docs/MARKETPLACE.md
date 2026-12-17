# Marketplace workflows

Customers and weavers have separate account experiences. Customers can preview the Studio as guests and sign in to save or send a design. Registered weavers receive matched requests through My work. Operations manages support and exceptions.

## Order lifecycle

| Stage | Owner | Record |
| --- | --- | --- |
| Request | Customer | Stores the design revision and attempts assignment in a transaction |
| Matching | System | [Offers the request to eligible weavers](MATCHING.md) in submission order. The first valid acceptance claims it |
| Accept | Weaver | Opens checkout for the locked design and standard price |
| Checkout | Customer | Accepts the current quotation for the chosen delivery or pickup option |
| Payment pending | Operations | Verifies full settlement outside the app and records it before production |
| Making | Weaver | Starts confirmed work and uses the locked production guide |
| Ready | Weaver | Records the finishing checklist and uploads a private finished-product photograph |
| Handover | Weaver and customer | Records actual carrier and tracking details or pickup readiness. The customer confirms receipt |
| Complete | System | Credits the accepted maker terms once and keeps a public textile passport |

Quote acceptance saves the order and moves it to **Payment pending**. It does not collect card details or trigger a transfer. Arrange external payment through Studio support. Keep financial credentials out of the conversation. Only Operations can attest settlement after independently checking the full amount against the accepted quote. The receipt table records the order, quote, operator account, amount in fils and Unix timestamp once per order. Stale acknowledgments and repeated confirmations cannot start weaving twice. Historical simulated payments remain in the database for migration purposes and never create a verified receipt.

Weavers enter dispatch details manually. The customer's receipt confirmation credits the accepted compensation once. A credit represents earnings owed. No money moves in the application. Bank details and payout requests are disabled on public deployments.

## Privacy and migration

Order messages and evidence photographs use order access checks. Conversations open after acceptance and stay scoped to the participants. Photos are decoded and re-encoded as still JPEGs, with metadata removed and size limits applied. Public passports omit buyer details, personal lettering, addresses, and the private evidence image. Weaver display names require attribution consent.

Before deploying to an existing instance, back up the SQLite database and session key using the existing [release procedure](RELEASE.md). Migrations add tables and columns, and existing order rows keep their legacy workflow flag. Start with a copy of production data to check row counts, account login, saved designs, and existing passports before restarting production.

## Usability session

Invite two participants and offer an Arabic or English run. Where possible, invite one older or less digitally experienced participant. Use separate test accounts and a fictional address. Ask the customer to design a bookmark, understand the price, message the weaver and check out. Ask the weaver to find and accept the request, locate the guide and mark the test piece ready. Observe the first action, time to find each action, errors, and any help requested. Ask each participant to explain the next step and whether they expect real money or delivery. Record observations only with consent.

The current demo does not establish practitioner approval, commercial demand, or actual income. A real service needs partner validation of material and payment terms, verified accounts, payment and logistics integrations, and a policy for disputes, refunds and real payouts.
