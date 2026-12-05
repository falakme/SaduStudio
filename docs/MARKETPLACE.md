# Marketplace workflows

Customers and weavers have separate account experiences. Customers can preview the Studio as guests and sign in to save or send a design. Registered weavers receive matched requests through My work. Operations manages support and exceptions.

## Order lifecycle

| Stage | Owner | Record |
| --- | --- | --- |
| Request | Customer | Stores the design revision and attempts assignment in a transaction |
| Matching | System | Reserves one eligible weaver. Declines and expiry release the reservation and attempt reassignment |
| Accept | Weaver | Opens checkout for the locked design and standard price |
| Checkout | Customer | Selects domestic delivery or pickup and confirms a simulated payment |
| Making | Weaver | Starts confirmed work and uses the locked production guide |
| Ready | Weaver | Records the finishing checklist and uploads a private finished-product photograph |
| Handover | Weaver and customer | Records simulated shipment or pickup and confirms receipt |
| Complete | System | Credits the accepted maker terms once and keeps a public textile passport |

Payments and courier events are simulations. The checkout accepts no card numbers. Earnings become available in the demo ledger when receipt is confirmed. Changes before purchase go through a design revision and renewed acceptance. Paid orders use support for exceptions. Existing orders continue on their legacy workflow.

## Privacy and migration

Order messages and evidence photographs use order access checks. An incoming weaver can see their own conversation for an active offer. Photos are decoded and re-encoded as still JPEGs, with metadata removed and size limits applied. Public passports omit buyer details, personal lettering, addresses, and the private evidence image. Weaver display names require attribution consent.

Before deploying to an existing instance, back up the SQLite database and session key using the existing [release procedure](RELEASE.md). Migrations add tables and columns, and existing order rows keep their legacy workflow flag. Start with a copy of production data to check row counts, account login, saved designs, and existing passports before restarting production.

## Usability session

Invite two participants and offer an Arabic or English run. Where possible, invite one older or less digitally experienced participant. Use separate test accounts and a fictional address. Ask the customer to design a bookmark, understand the price, message the weaver and check out. Ask the weaver to find and accept the request, locate the guide and mark the test piece ready. Observe the first action, time to find each action, errors, and any help requested. Ask each participant to explain the next step and whether they expect real money or delivery. Record observations only with consent.

The current demo does not establish practitioner approval, commercial demand, or actual income. A real service needs partner validation of material and payment terms, verified accounts, payment and logistics integrations, and a policy for disputes, refunds and real payouts.
