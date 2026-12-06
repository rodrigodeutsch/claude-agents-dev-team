# Tracking playbook

## Track for decisions
Start from the question the plan must answer ("which channel brings sign-ups under 20 per lead?") and track only the events that answer it.

## Events
- Name them object_action in lowercase: `signup_completed`, `trial_started`, `checkout_completed`.
- Minimum for a launch: page view, call-to-action click, sign-up started, sign-up completed, purchase or trial started.
- Each campaign names exactly one conversion event, set up in the ads platform and in analytics before it starts.

## UTM tags
- Every paid or partner link has `utm_source`, `utm_medium`, `utm_campaign` (and `utm_content` for the ad variation).
- Lowercase, words joined by hyphens, one spelling per source (`linkedin`, never also `li`).
- No personal data in a URL (emails, names, ids).
- Click the final link and check the landing URL keeps the tags.

## Reading results
- Compute rates from the counts; do not eyeball charts.
- Compare the same period length and the same attribution window.
- Name the source and period of each number. If a number is missing, say so instead of estimating it.
- Platforms over-report their own conversions; check against analytics or the product's database.
