# Instagram autopilot: setup guide

This runs for free on GitHub. Every day at about 7:50 pm India time it takes the next reel from the list, makes the pictures, adds the voice, builds the video, and posts it to @sexyblackwhite_com with the "AI info" label switched on. Nothing runs on your laptop.

You do the setup once. It takes about 45 minutes. Do the steps in order.

Never paste a password or token into a chat. Tokens go only into GitHub's "Secrets" boxes in Part 3.

---

## Part 1. Instagram side (Meta developer app)

You need a free Meta developer app that is allowed to post to your account. Meta changes its screens now and then, so a button may be named a little differently.

1. Go to developers.facebook.com and log in with your Facebook account. Accept the developer terms if asked.
2. Click My Apps, then Create App. Pick the option about managing messaging and content on Instagram (the "Business" type). Give it any name, for example "Page Autopilot".
3. In the app dashboard, find Instagram, then "API setup with Instagram login". Click it.
4. Under "Generate access tokens", click Add account and log in to @sexyblackwhite_com. It must be a Business or Creator account. You said it is.
5. Make sure these two permissions are ticked: instagram_business_basic and instagram_business_content_publish.
6. Click Generate token next to your account and accept. Meta gives you a long token. Copy it into a private note on your phone. This is your IG_ACCESS_TOKEN. It lasts 60 days, and the autopilot refreshes it for you.
7. On the same page, copy the Instagram account ID number next to your account. This is your IG_USER_ID.

If Meta says the account must be a tester: in the app dashboard go to App roles, then Roles, add your Instagram account as an Instagram Tester. Then open Instagram, go to Settings, Apps and websites, Tester invitations, and accept.

---

## Part 2. Cloudflare side (free pictures)

You already did this for Colab. Use the same Account ID and the same Workers AI token (Read and Edit on Workers AI). Keep them handy.

---

## Part 3. GitHub side

1. Make a free account at github.com if you do not have one.
2. Click New repository. Name it `reel-autopilot`. Choose **Public**. This matters: free GitHub Pages hosting needs a public repo, and Instagram needs a public web address for each video. Your secrets stay private. Only the scripts and reel scripts are public. Click Create repository.
3. Unzip the file I gave you. On the new repo page click "uploading an existing file". Open the unzipped folder, select everything inside it (including the hidden-looking `.github` folder), and drag it all into the browser. Wait for the upload to finish, then click Commit changes.
4. Click the Actions tab. You should see three workflows: "Make and post a reel", "Write new reel ideas", "Keep the Instagram token alive". If you do not see them, the `.github` folder did not upload. In that case click Add file, Create new file, type `.github/workflows/daily.yml` as the name, and paste the contents of that file from the zip. Repeat for `ideas.yml` and `token.yml`.
5. Go to Settings, Pages. Under Build and deployment, set Source to **GitHub Actions**.
6. Go to Settings, Secrets and variables, Actions, tab Secrets, New repository secret. Add these four, one at a time. The name must match exactly:
   - `CF_ACCOUNT_ID`
   - `CF_API_TOKEN`
   - `IG_USER_ID`
   - `IG_ACCESS_TOKEN`
7. Optional but recommended, so the token renews itself: create a fine-grained personal access token at github.com/settings/personal-access-tokens. Give it access to only the `reel-autopilot` repo, with the permission Secrets set to Read and write. Add it as a fifth secret named `GH_PAT`. If you skip this, the autopilot will open an issue on GitHub when the token needs your attention.

---

## Part 4. Test before going live

1. Actions tab, click "Make and post a reel", click Run workflow. Tick **dry_run** and run. This does everything except the final post: it makes the pictures, builds the video, puts it on the public address, and checks that Instagram accepts your token and can reach the video. It takes about 8 to 12 minutes.
2. When it is green, open the run and download the video from the Artifacts section at the bottom. Watch it.
3. If it is red, open the failed step and send me a screenshot of the error. Nothing is posted on a dry run.

## Part 5. Going live

**Review mode (default).** Each day the autopilot builds the next reel and waits. Download it from the run, watch it, and if you like it, run the workflow again with **post_now** ticked. That posts the waiting reel.

**Fully automatic.** When you trust it (I suggest after 3 to 5 reels), go to Settings, Secrets and variables, Actions, tab Variables, New repository variable. Name `AUTO_POST`, value `true`. From then on it builds and posts on its own every day.

First reel in the list is "We're back". Then reels 3, 5, 4, 6 and the new ones.

## Day to day

- **To stop it:** Actions tab, "Make and post a reel", the three dots, Disable workflow. Or set `AUTO_POST` to `false`.
- **Pictures with logos or odd faces:** the autopilot picks the best of two pictures per scene, but it cannot see everything. That is why review mode exists.
- **New reel ideas:** the workflow "Write new reel ideas" runs every Sunday. It asks a free AI model for five new scripts, rejects anything with banned topics or brand names, and saves the good ones to `content/drafts.json` for you to read. To let them go straight into the queue, add a variable `AUTO_APPROVE_IDEAS` = `true`. I would keep this off until you have read a few drafts.
- **Queue running low:** GitHub opens an issue named "Queue is running low" when fewer than 3 reels are left. You will get an email.
- **Something breaks:** GitHub opens an issue named "Autopilot failed" with a link to the run. You will get an email.
- **Timing:** change the line `cron: "20 14 * * *"` in `.github/workflows/daily.yml`. The time is in UTC. India time is UTC plus 5:30. Check your Instagram Insights after a week to find your best hour.

## What I could not test from here

I tested the video making, the voice, the picture picking, the queue, the idea checker, and the posting steps (against a stand-in for Instagram's server). I could not test these, because they need your real accounts:

1. Whether Instagram accepts the AI-label setting (`is_ai_generated`) with your token. If it does not, the post step stops with an error and posts nothing. I will not post without the label.
2. Whether Instagram can fetch the video from the GitHub Pages address. The dry run checks that the address works from GitHub's side.
3. Whether your Meta app can post without going through Meta's app review. For your own account, in development mode, it normally can.
4. Whether the refreshed token has a new value or the same one. The workflow handles both.

If any of these fails, send me the red error text and I will fix it.

## Rules the autopilot follows

- Every post carries the AI label, and the caption ends with a line saying the visuals are AI-generated.
- The people in the pictures are AI-made. They are never presented as real members, couples or testimonials.
- No music, so there is no copyright claim risk. The voice is a free open-source voice.
- It posts one reel a day. It never likes, follows, comments or messages anyone.
