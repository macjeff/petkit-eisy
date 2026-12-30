# Petkit Feed & Water for eisy

NEW in 1.1: Now supports UD Mobile and Alexa direct alerts (requires the [Alexa Devices plugin](https://github.com/macjeff/alexa-devices-eisy)).

Feed & Water for your pets, run by your eisy. Give a snack by voice or on a schedule, and get told when the food is running low or the water fountain needs attention.

**Examples:**
- Say "Alexa, give my pets a snack" and Alexa runs an eisy program that feeds 1/5 cup
- When your water fountain needs water, one program sends you a message (Water Low, or a refill reminder every 7 days)
- When the food is low, a program reminds you to refill the feeder
- Feed 1/2 cup every evening, or only when nobody is home

**Feeders:**
- Feed Now in five portions, 1/10 to 1/2 cup, with repeat protection against double feeding
- Food empty, food left (estimate), food low and desiccant days left
- A Refilled button on each feeder node sets the estimate back to 100 percent
- Hours since the last feeding and until the next
- Grams fed today, grams planned today and feedings today
- Power source (Mains or Backup Battery), backup battery level and a Backup Battery Low flag, so a program can warn you when the power is out or the backup batteries are weak
- Firmware version

**Water fountains:** how many times your pets drank today (Drinks Today) and hours since the last drink, an Alert value (OK, Water Low, No Update, Refill Due, Offline), days since refill, days until cleaning, fault, hours since update, filter life, pump, battery, drinks today for all fountains together, battery voltage, supply voltage (a check on the power adapter) and firmware. A Water Refilled button on each fountain node restarts the refill count. Fountains are slow by design: the pump only runs when a pet comes to drink, so Water Low, and the fact that you refilled, may not show until the next drink.

You need: a Petkit login (use a second account with your devices shared to it, because Petkit allows one login at a time), and internet. For voice, Alexa must already be connected to your eisy.

Updating from 1.0.2: nothing is removed. Restart the plugin twice and the new values appear on your existing nodes.

Updating from 1.0.0: the fountain nodes are removed at the first start and added again at the second start (restart the plugin once when the notice asks). The feeders are not touched. Please refile the fountains and check programs that use them.

Please note: this dispenses real food. Test programs carefully and keep your feeder's own schedule for regular meals. Food left is an estimate. Unofficial: Petkit can change or block it. Feeder features were built on the Fresh Element Solo; other models may differ.

![A Petkit feeder on the eisy](petkit_feeder.png)

**Price:** 7-day free trial, then $10. In eisy-ui open Plugins, add a Store plugin, and pick **Petkit** (author macjeff).

## Phone alerts (UD Mobile)

Supports direct UD Mobile alerts, with no program to write: feeder empty or low on food, fountain water low, refill due or offline, filter used up, cleaning due, pump fault, desiccant, power on backup battery, backup battery low and lost Petkit sign-in. Off until you turn them on.

1. On your phone, install the UD Mobile app, sign in to this eisy and allow notifications.
2. In this plugin's Configuration, add a custom parameter named `phone_alerts` with the value `yes`, and Save.
3. Optional: to alert one UD Mobile group only, add `alert_group` with the group's name exactly as UD Mobile shows it.
4. Optional: add `alert_skip` with the alerts you do not want, separated by commas: feeder, food, food level, desiccant, power, backup battery, fountain, filter, pump, cleaning, sign-in.
5. Reload the eisy page, open the Petkit Controller node and press **Send Test Alert**.

## Alexa alerts

Supports Alexa alerts (requires the Alexa Devices plugin): your Echo or speaker group says the same alerts. Off until you turn them on.

1. Install **Alexa Devices**, version 2.2 or newer (2.1 works with Echo numbers only), from the eisy plugin store, and sign it in to Amazon. Page: https://github.com/macjeff/alexa-devices-eisy Forum: https://forum.universal-devices.com/topic/47873-alexa-devices-21-speaks-for-other-plugins/
2. In this plugin's Configuration, add `alexa_alerts` with the value `yes`, and Save.
3. Choose the Echo (optional): see **Pick which Echo speaks** below. Leave `alexa_device` empty and every Echo speaks.
4. Optional: `alexa_message` for your own wording, with {what} where the alert goes. Start it with `[announce]` for a chime.
5. Press **Send Test Alert**. The Echo says it within a few seconds.

- **alexa_device**: which Echo or speaker group speaks. Leave it empty and every Echo speaks. To use one, type its **name** (for example `Kitchen`) or its **number** (for example `5`). Capitals, spaces and apostrophes do not matter: `Jeffs office` finds Jeff's office. Names need Alexa Devices 2.2 or newer. See "Pick which Echo speaks" below for how to find the name and the number.

### Pick which Echo speaks

By default every Echo speaks. To use just one:

1. In eisy-ui, open the **Alexa Devices** plugin and click its **Announcements** node.
2. Press **Set Target**. The list shows every Echo and speaker group with its number, like **Kitchen (5)** or **Jeffs office (11)**. Do not choose one; just read it and close the list.
3. Open this plugin's **Configuration** page, add the setting **alexa_device**, and type the name (`Kitchen`) or the number (`5`). Press **Save**.
4. Press **Send Test Alert** on this plugin's controller node and listen. The Echo you picked should speak.

Good to know:
- A name or a number both work. Names are easier to read; numbers are shorter.
- If two Echos have similar names, type the whole name. A name that fits two Echos is refused, and the log says so.
- If the name matches no Echo, nothing is spoken and the log says "no Echo called ...". Check the spelling against the Set Target list.
- Speaker groups work too, so one group can reach many Echos.
- If you ever delete and reinstall Alexa Devices, names keep working, but numbers might change. Check the Set Target list again.
- To pick the Echo for one message only, start `alexa_message` with `[device Kitchen]` or `[device 5]`. Start it with `[announce]` for the announcement chime. You can use both: `[device Kitchen] [announce] Heads up. {what}`.

`alert_skip` applies to both. Alerts are checked once a minute, starting a few minutes after the plugin starts. They are extra notice only, and Petkit's cloud can be slow to report: check your pets' food and water yourself.

## Details

Shows your Petkit feeders and fountains as eisy nodes so programs can react to them, and lets programs feed your pets.

**Warning, please read:**
- **This feeds animals.** Feed Now dispenses real food. A program that loops or fires twice can overfeed a pet, so test programs carefully and keep the repeat protection (below) turned on. Do not depend on this plugin as the only way your pet gets fed: the Petkit schedules inside the feeder keep working on their own, use those for regular meals.
- **Unofficial.** Petkit has no public interface for this. The plugin talks to the Petkit cloud the way the phone app does, through the community pypetkitapi library (MIT). Petkit can change or block it at any time, and using it may be against Petkit's terms. Feeding and readings need internet and can take several seconds.
- **Use a second Petkit account.** Petkit allows only one active login per account, so signing in here would log your phone out. Create another Petkit account and share your devices to it from the app, then use that login here.

**Feeder nodes:** online (Online/Offline), food (OK/Empty), food left (estimate) in percent, food low (estimate) Yes/No, desiccant days left, hours since last feeding, hours until next feeding, door (Closed/Open/Not reported), fed today (grams), planned today (grams), feedings today, **power source** (Mains or Backup Battery, so a program can tell when the power is out), **backup battery level** (a number from 0 to 4 as Petkit reports it), **backup battery low** (Yes/No) and firmware. **Commands:** Feed Now with a portion of 1/10, 1/5, 3/10, 2/5 or 1/2 cup (the five amounts the Fresh Element Solo offers, 10 to 50 grams), Refilled, and Set Food Left (a percent from 0 to 100, to correct the estimate by hand). Example program: `If Time is 10:00 PM Then Petkit Feeder 'My Feeder' Feed Now 1/2 cup`. Every feeder node, including any added later, has all three commands, plus eisy's built-in Query.
**Fountain nodes (read-only):** online (Online/Offline), filter life %, water low, pump running, battery %, pump hours today, **drinks today** (how many times a pet came to drink, as Petkit reports it), hours since the last drink, fault (Yes/No), days until the next cleaning reminder, drinks today for all fountains added together (the total the Petkit app's Drinking page shows), firmware, supply voltage (the power adapter or USB; 0 means nothing is plugged in) and battery voltage. A low or failing supply voltage can point to a bad power adapter.

**Restart Plugin button:** the controller node has a "Restart Plugin" command, so a program (or UD Mobile) can restart the plugin.

**Hours since last feeding:** Petkit only reports the feedings of the current day, so the plugin remembers the newest feeding it has seen (saved in persist/foodlevel.json) and counts the hours from it. It shows -1 only until the plugin has seen its first feeding after being installed or updated.

**Door:** some feeders report their door through the Petkit cloud and some do not (the Fresh Element Solo did not change its door reading when the door was opened). The setting `door_supported` (default yes) controls this. Set it to no and the Door property shows Not reported instead of a stale Closed.

**Refresh:** readings refresh about every five minutes on their own. eisy's built-in Query on any feeder or fountain node refreshes them right away: the plugin asks Petkit once and updates every node. It is skipped if a refresh is already running, and the Petkit answer arrives a few seconds after the command.

**Repeat protection:** setting `feed_lockout_seconds` (default 300). A second Feed Now on the same feeder inside that many seconds is ignored and logged. Set it to 0 to turn the protection off. Each refused or sent feed is logged ("Petkit feed ... sent / NOT sent").

**Food:** the Petkit cloud only reports Empty or OK for the Fresh Element Solo, it has no level. So the plugin keeps its own ESTIMATE of how full the hopper is:
- The estimate starts at 100 percent. Press Refilled (or run the Refilled command from a program, for example when you tell a voice assistant the feeder is full) every time you fill the hopper. Set Food Left puts the estimate at any percent you choose. The feeder's own side button is not seen by the Petkit cloud, so it does not change the estimate.
- Once a day at 23:50 (plugin time zone) it subtracts the daily amount (`daily_cups`, default 0.5 cup) but only if the feeder still has a feeding plan. If you turn the feeding plan off in the Petkit app, nothing is subtracted that day.
- Every Feed Now command subtracts its own portion, so extra feedings sent from a program are counted. Feedings you start in the Petkit app or by hand are NOT counted, so the estimate can read a little high.
- When the feeder says Empty, the estimate is set to 0. When it later says OK after being Empty, the estimate is set to 100 (a refill).
- Food Low (estimate) turns Yes when the estimate is at or under `low_percent` (default 12.5). It is only a guess, not a measurement.
- The estimate is saved in the plugin's persist folder (foodlevel.json), so it survives restarts and reboots.

**Setup:** type your Petkit login (the second account) into the plugin configuration and restart. If three checks in a row fail, the notice "Petkit: connection lost, restart plugin" appears on the plugin page. If you clear it, it stays cleared while that same problem continues. Then set hopper_cups to the cups a full hopper holds (Petkit lists 12 for the Fresh Element Solo), daily_cups to what the feeding plan gives per day, and low_percent to the level where you want the warning.

**Fountains (slow by design):** a fountain pump only runs when its sensor sees a pet, and the Petkit cloud only learns about low water when the pump tries to run and cannot. So Water Low, and also the fact that you refilled it, may not show until the next time the sensor is triggered (a pet walks up to drink). A quiet or sleeping fountain sends nothing at all. Waking the unit in the Petkit app, or turning it off and on with water in it, makes the pump try at once. Because of this each fountain also has an **Alert** value (OK, Water Low, No Update, Refill Due, Offline), **Days Since Refill**, **Hours Since Update** and a **Water Refilled** command (a button on the fountain's node page in eisy, not on the fountain itself). The day count also restarts by itself when a pet drinks after you refill and Petkit reports Water Low back to No. Use one program that watches every fountain Alert, for example: if any fountain Alert is not OK, send a push.

When you update from 1.0.2 nothing is removed: restart the plugin twice and the new values appear on your existing nodes (the second restart attaches them). Drinks today counts the visits Petkit has recorded for the day; a fountain only reports a visit when it syncs, so the number can lag a little behind the Petkit app.

When you update from 1.0.0 or 1.0.1 the fountain nodes are deleted at the first start and added again at the second start (restart the plugin once when the notice asks you to), because they gained new values. The feeders are not touched. The fountain nodes MAY move out of their folder: please refile them and check any programs that use them.

Third-party notices and license texts are in THIRD_PARTY_NOTICES.md. This plugin's own code is MIT licensed; see LICENSE.md.

## Settings (configuration page)

Read first: this uses Petkit's unofficial cloud interface and Feed Now dispenses real food. Keep the repeat protection on.

Enter these values and restart the plugin:

- **username**: the email of your Petkit account. Use a second account that your devices are shared to, because Petkit only allows one active login per account and the phone app would otherwise be logged out.
- **password**: that account's password.
- **region**: the Petkit app region, normally `US`.
- **timezone**: your time zone name, for example `America/New_York`. It is used to show feeding times and for the daily food estimate at 23:50.
- **feed_lockout_seconds**: a second Feed Now on the same feeder within this many seconds is ignored. Default 300. Use 0 to turn the protection off.
- **door_supported**: yes or no. Default yes. Some feeders do not report their door through the Petkit cloud (the Fresh Element Solo does not). Set no and the feeder Door property shows Not reported.

### Fountain alerts

- **stale_hours**: Alert shows No Update when the pump readings have not changed for this many hours. Default 48. Use 0 to turn it off, for example when everyone is away and nobody is drinking.
- **refill_days**: Alert shows Refill Due this many days after the last refill. Default 7. Use 0 to turn it off. Add **refill_days_kitchen** (the first word of the fountain's name, lower case) to give one fountain its own number.

### Food left estimate (feeders)

The Petkit cloud only says Empty or OK, so the plugin estimates the level and saves it so it survives a reboot.

- **hopper_cups**: how many cups a full hopper holds. Default 12 (Petkit's figure for the Fresh Element Solo). If the feeder runs Empty while the estimate still shows plenty, lower this number.
- **daily_cups**: how many cups the feeding plan gives per day. Default 0.5. Subtracted once a day at 23:50, only when the feeder has a feeding plan.
- **low_percent**: Food Low (estimate) turns Yes at or under this percent. Default 12.5, which is about 1.5 cups of a 12 cup hopper.

Steps: 1) Fill the hopper. 2) Run the Refilled command on the feeder node (or from a program) to set the estimate to 100. 3) Use the Food Low (estimate) property in your programs to be warned. Feed Now amounts are subtracted automatically. Feedings made in the Petkit app are not counted. To correct the estimate by hand, run Set Food Left with a percent from 0 to 100. To refresh the readings right away, run eisy's Query on any feeder or fountain node.

## Plugin notices

The messages this plugin shows on its own page about a problem (a failed sign-in, a lost connection and the like) can also alert you. Each is a separate setting, off until you add it: add a custom parameter named `Alert on plugin problem to UD Mobile` with the value `yes`, and/or one named `Alert on plugin problem to Alexa` with the value `yes`, then Save. Optional: `notice_group` sends the UD Mobile ones to another group than `alert_group`. Each problem is sent once, when it first appears. Alexa speaks on the Echo or speaker group set in `alexa_device` (empty or 0 is All Devices) and needs the Alexa Devices plugin.

FULLY COMPATIBLE WITH NEW EISY PLUGINS.
