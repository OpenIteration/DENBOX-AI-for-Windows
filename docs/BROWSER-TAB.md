# Share one tab of Chrome or Edge with DENBOX AI

DENBOX AI reads the web in a browser window of its own, which is signed in nowhere. To look at your own orders, your member price or your cart it needs **one tab** of your own browser in which you are signed in. You share that tab yourself, for one task, for 30 minutes at most.

**You do not have to.** Without it DENBOX AI compares prices as anybody sees them, and says that it could not look at your orders.

**Nobody has tried this on a real PC yet.** What was tried and what was not is in [CHAT_AGENT.md](CHAT_AGENT.md#what-was-tried).

## Set it up, once for each browser

You need Google Chrome or Microsoft Edge, version 116 or later. No administrator is needed. The extension is not in a store, so you load it from a folder.

1. In DENBOX AI open **Preferences, Privacy**. Press **Allow Google Chrome** or **Allow Microsoft Edge**.
2. Press **Show the folder**. File Explorer opens the folder `extension`. Leave that window open.
3. In the browser, type this address:
   - Chrome: `chrome://extensions`
   - Edge: `edge://extensions`
4. Switch on **Developer mode**. In Chrome it is at the top right, in Edge on the left.
5. Press **Load unpacked** and choose the folder from step 2: `%LOCALAPPDATA%\DENBOX AI\data\shared-tab\extension`.
6. Press the puzzle piece beside the address bar and pin **DENBOX Tab**, so that its button stays in sight.

The browser may remind you now and then that an extension in developer mode is on. A company can switch developer mode off; then this does not work on that PC. Please do not change such a rule for DENBOX AI.

## Use it

1. Write in the message box what you want to buy. DENBOX AI asks for the tab only if your message speaks of earlier orders, a member price, your saved address or a shared tab, or says to prepare the order, or if you say “order it” to an offer. **Set up** there opens the page of Preferences.
2. Open the page of the shop in your browser, and sign in there if you want your orders looked at.
3. Press the button of DENBOX Tab. It shows the site, what the tab is for and what DENBOX AI may do. Press **Share this tab**.
4. The button says **ON** on that tab. Press it to stop, or press **Stop sharing** in DENBOX AI.

It also ends by itself: when the time is over, on another site, and when you close the tab, the browser or DENBOX AI. If a shop signs you in or lets you pay at another address, sharing ends there, and that is right. Come back to the shop, say that you are done, and share the tab once more.

## What DENBOX AI may do there

The extension shows which of these you allow, before you press **Share this tab**:

| Level | What for |
|---|---|
| Read | the page that is open there |
| Open pages | also other pages of that shop, such as your list of orders. Nothing is typed or pressed |
| Fill in | also type and press, each after a question of its own: for your member price, the cart and an order |

It presses only buttons whose names it knows to be harmless, such as **Add to cart**. Many ordinary ones are not on that list, and those are yours. **Checkout** in a cart has a question of its own, and only if everything the page shows says that it does not pay. In many shops you press it yourself.

## What it sees

It sees the text, links and fields of that one tab, on that one site. This can hold your name and your orders. It goes to DENBOX AI on this PC and to nobody else.

It never sees your other tabs, saved passwords, cookies or history. A page with a field for a password, a card or a code is not read at all. It presses no button that pays, orders or signs up for something, also after a yes.

## Take it back

1. In DENBOX AI: **Preferences, Privacy, Take back** beside the browser. From that moment this browser shares no tab and is not let in again. A tab of the other browser stays shared. If the entry in the registry cannot be removed, DENBOX AI says so and names its place.
2. In the browser, on the page of extensions: **Remove** beside DENBOX Tab. DENBOX AI cannot do that for you.

## What is written on your PC

Nothing before you press **Allow**. After that:

| What | Where |
|---|---|
| The program `DENBOX Tab.exe`, the folder `extension`, and the file that names the program | `%LOCALAPPDATA%\DENBOX AI\data\shared-tab` |
| One entry for each browser that you allow, only for your Windows account | `HKEY_CURRENT_USER\Software\Google\Chrome\NativeMessagingHosts\local.denbox.tab` or `HKEY_CURRENT_USER\Software\Microsoft\Edge\NativeMessagingHosts\local.denbox.tab` |

**Take back**, removing the chats in **Remove data from this PC…**, and uninstalling DENBOX AI take the entry away. If you only delete the folder of the ZIP, press **Take back** first.

## If it does not work

- **Preferences say that the extension has not called yet:** that can be so although all is in place. The extension connects only while its small window is open or a tab is shared. Press the button of DENBOX Tab in the browser.
- **There is no button for your browser in Preferences:** Windows does not know Chrome or Edge on this PC. Other browsers are not supported.
- **The extension says that DENBOX AI is not open:** open DENBOX AI, and look whether the browser is still allowed in Preferences, Privacy.
- **After an update of DENBOX AI** the extension may ask to be loaded again: on the page of extensions press the round arrow beside DENBOX Tab.
- DENBOX AI has to be on a disk that keeps rights. On most USB sticks the tab cannot be shared.
