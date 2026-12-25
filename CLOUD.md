# GitHub Actions and ntfy

Open [Stuttgart mini jobs](https://github.com/Aditya74747/minijobwatcher/actions/workflows/watch.yml). Under **Run workflow**, keep the branch on **main** and choose a mode. **check** is the default.

- **test** publishes a single test notification. It avoids all job boards and leaves history unchanged.
- **check** starts a real check. Only new verified jobs generate messages. A green check with zero alerts can be normal. The run summary counts matches, delivered listings and source warnings. The workflow does not push changes to the local HTML dashboard.

On the configured computer, open **Subscribe.html** inside the mini jobwatcher folder. Open the linked topic in your browser or copy the topic name into the ntfy app with the default server ntfy.sh. Allow notifications, then run the test. Anyone with the topic name can read or post messages. Keep the subscription link private. [ntfy phone instructions](https://docs.ntfy.sh/subscribe/phone/).

## Schedule

The [workflow](.github/workflows/watch.yml) includes the GitHub scheduler. It checks every 20 minutes through a self-starting chain: each check run starts the next check 20 minutes after it began (the **next** job), using GitHub's built-in token and no extra secret. GitHub's own scheduler fired only once in the first day, so the cron (`50 * * * *`) is just an hourly backstop: a scheduled run checks only if no check has started in the last 30 minutes, which restarts a broken chain, and otherwise does nothing. A check you start by hand takes over the chain instead of doubling the rate. Test runs never chain. If no check has run for over an hour, run **check** once by hand. To stop all runs, use **… → Disable workflow**. There is no need to run Windows Task Scheduler or cron-job.org. The job runs on GitHub with the PC off. GitHub may delay or skip scheduled runs under load. Inactive public repositories can have schedules disabled after 60 days. See [GitHub schedule documentation](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule).

To change the schedule, edit the cron line on main. For hourly checks use `'11 * * * *'`. To pause everything, open the workflow and use **… → Disable workflow**. Re-enable it there and run **check** once to confirm. A concurrency group prevents overlapping checks.

## Commute and sources

Cloud checks use the public Hauptbahnhof (A.-Klett-Platz) stop in Stuttgart with a 25-minute allowance at the start and end of the day. The allowance counts toward the 120 minutes each way. The S-Bahn platforms at Hauptbahnhof (tief) are a second starting point with 28 minutes, which includes the walk down. The PC uses the more precise local origin. Results may differ. Verify the specific shift with VVS. The cloud runner retrieves the public VVS feed once per week when the Actions cache is available. No private files are included in that cache.

All 45 sources follow the same board access limits as the local project. The dashboard also includes manually selected links. These are excluded from cloud alerts. Failed sources are reported in the run summary. Inspect individual source warnings even when the overall check succeeds.

## Deployment notes

1. Keep [GitHub Actions](https://github.com/Aditya74747/minijobwatcher/settings/actions) enabled. The watch job requests repository contents write access for encrypted alert state only.
2. In [Actions secrets](https://github.com/Aditya74747/minijobwatcher/settings/secrets/actions) store **MINI_NTFY_TOPIC** as a random topic name without the URL prefix. **MINI_STATE_KEY** is a random 32-byte key in hexadecimal. The configured PC retains a private recovery copy in the ignored cache folder. Protect it and keep a secure backup. Never paste values into issues, YAML or logs.
3. This repository has a dedicated **state** branch. Its watch.enc holds encrypted cloud job metadata, access pauses and previously shown ID hashes. The initial hash set covers the jobs already shown on the PC. Do not delete this branch, edit the encrypted file or change the key independently. A missing or invalid state fails the job instead of resending the entire backlog.
4. To initialize an independent deployment, use cloud.seal with the new key to encrypt a JSON object with version 1, an array named seen and an empty object named cache. Seed seen with existing display IDs if appropriate. Commit only the ciphertext as watch.enc on an independent state branch before enabling the workflow. Do not copy another deployment's secrets or history.
5. The cloud runner uses Ubuntu's Python 3 and cryptography package. The local dashboard itself uses the standard library. Cloud tests require cryptography. From the configured PC run `python -B -m unittest -v test_tracker test_cloud`. See [GitHub manual runs](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/manually-run-a-workflow) and [repository secrets](https://docs.github.com/en/actions/how-tos/write-workflows/choose-what-workflows-do/use-secrets).

