# HuntØver assisted apply (Chrome / Edge)

Fills an application form on Lever, Greenhouse, Ashby, SmartRecruiters and Workable from your
HuntØver data. **You review the form and click Submit yourself.** The extension never submits,
never touches CAPTCHAs, and never ticks consent boxes. It only talks to `http://localhost:8000`.

## Install (once)

1. Start HuntØver (the API must be running on localhost:8000).
2. Open `chrome://extensions` (or `edge://extensions`), switch on **Developer mode**.
3. **Load unpacked** and choose this `extension/` folder.

## Use

1. In the Action Center, press **Apply with assist** on a ready card (shown for supported boards).
2. The application form opens with a HuntØver panel. Press **Fill form**.
3. It fills in phases, and the panel shows live progress: (a) your profile details at once,
   (b) the CV and cover letter files, (c) questions last, in parallel, each with a 20 s limit. Saved
   answers (work rights, notice period...) fill straight away. Each step has its own error message
   and the extension console (`[HuntØver] ...`) logs every step with its timing.
4. Questions with no saved answer appear in the panel with a **Draft my answer** button. The model
   is only called when you press it. Edit the draft, then **Accept and save**: the answer is filled
   in and saved to your answer bank for next time.
5. Personal questions (gender, ethnicity, disability, age...) are left for you.
6. Check everything, press the form's own Submit button. When the confirmation page appears the
   panel marks the job as applied in HuntØver. If it does not, press **Mark as applied**.

Set your GitHub and portfolio links once with `PUT /profile` (fields `github`, `portfolio`).
