"""Add the Presenter Console v2 test cases to TestRail (project 2, suite 6 'Presenter Console').

Source: code review of wtv.presenter-console-v2 (master @4588cfb, 14 Dec 2026), plus the
admin 'Connectstudio Console' link (wtv.sharestudio2.0 CustomEvent/index.js) and the
portal command listener (wtv.sharestudio-portal usePortalRefreshListener.js).

The suite already holds two top-level sections, which are kept:
  * 67 Presenter  -> what a Presenter (console role PRESENTER, 'Speaker' view) uses
  * 68 Producer   -> what only a Producer (console role PRODUCER, 'Producer' view) uses
Feature sub-sections are created under them on the first real run.

    python testrail_presenter_console_cases.py --dry-run   # print, send nothing
    python testrail_presenter_console_cases.py             # create missing sections + cases
    python testrail_presenter_console_cases.py --map       # print key -> case id JSON

Re-running skips any case whose exact title already exists in its section. Nothing is
ever edited or deleted.
"""

import argparse
import json

from testrail_upload import call, load_credentials

PROJECT_ID = 2
SUITE_ID = 6
PRESENTER, PRODUCER = 67, 68
TEMPLATE_TEXT = 1
TYPE_FUNCTIONAL = 6
TYPE_USABILITY = 12
PRIORITY = {"H": 3, "M": 2, "L": 1}

BUILD = "Presenter Console v2 (wtv.presenter-console-v2) at 4588cfb or later on dev."
OPEN = ("Open it from admin > Sessions > the session > Manage Webcast > 'Connectstudio Console' "
        "(token login), unless the case says otherwise.")
SLIDES = "The session is a Video + Slides (videoSlide) webcast with at least 5 slides uploaded."
PRODUCER_PRE = "Logged in as an admin user whose Presenter Role is Producer, with the role dropdown set to Producer."
SPEAKER_PRE = "Logged in to the console with the role dropdown set to Speaker (or as a Presenter-role user)."
PORTAL = "The session's attendee page is open on the portal in a second browser."

# key: (parent section id, sub-section name, shared preconditions)
SECTIONS = {
    "login": (PRESENTER, "Login & Access", [BUILD]),
    "header": (PRESENTER, "Header & Session Info", [BUILD, OPEN]),
    "slides": (PRESENTER, "Slides", [BUILD, OPEN, SLIDES, SPEAKER_PRE]),
    "control": (PRESENTER, "Take Control", [BUILD, OPEN, SLIDES, SPEAKER_PRE]),
    "qna": (PRESENTER, "Q&A", [BUILD, OPEN, SPEAKER_PRE, "Q&A is enabled for the session on the portal."]),
    "status": (PRODUCER, "Webcast Status Control", [BUILD, OPEN, PRODUCER_PRE]),
    "role": (PRODUCER, "Role & Views", [BUILD, OPEN, PRODUCER_PRE]),
    "streamcheck": (PRODUCER, "Live Stream Check", [BUILD, OPEN, PRODUCER_PRE]),
    "refresh": (PRODUCER, "Refresh Portal", [BUILD, OPEN, PRODUCER_PRE, PORTAL]),
    "backup": (PRODUCER, "Push to Backup Stream", [BUILD, OPEN, PRODUCER_PRE, PORTAL]),
    "groups": (PRODUCER, "Groups", [BUILD, OPEN, PRODUCER_PRE, "Webcast status is preview or live."]),
    "lpc": (PRODUCER, "Live Page Control", [BUILD, OPEN, PRODUCER_PRE, PORTAL]),
    "thumbs": (PRODUCER, "Producer Slide List", [BUILD, OPEN, SLIDES, PRODUCER_PRE]),
    "vod": (PRODUCER, "On-Demand Playback", [BUILD, OPEN, PRODUCER_PRE, "Webcast status is postLive or onDemand."]),
}

# (key, section, priority, title, steps, expected[, extra precondition])
CASES = [
    # ---------------------------------------------------------------- Login & Access
    ("PC-L01", "login", "H", "Check the admin 'Connectstudio Console' button opens the console in a new tab and logs in automatically",
     "In admin open a session's Manage Webcast page. Click 'Connectstudio Console'.",
     "A new tab opens /login?token=...&sessionId=<webcastId>, shows 'Trying to login with connect studio token' and lands on the console without asking for credentials."),
    ("PC-L02", "login", "H", "Check after token login the console shows the right session ID and webcast title",
     "Log in with the admin console button. Hover the Session and Webcast values in the header.",
     "The Session tooltip shows the session ID of the webcast that was opened and the Webcast tooltip shows its title."),
    ("PC-L03", "login", "H", "Check an invalid or expired token is refused with an error",
     "Open /login?token=invalid123&sessionId=<valid id>. Then repeat with a token that has expired.",
     "No console is shown. An error is shown (toast or the Authentication Error page) and the user stays logged out."),
    ("PC-L04", "login", "M", "Check a token login without a sessionId fails cleanly",
     "Open /login?token=<valid token> with no sessionId parameter.",
     "Login fails with an error message; no blank or broken console is shown."),
    ("PC-L05", "login", "L", "Check the Login button on the token form retries the token login",
     "Open a token login URL that fails once (e.g. API briefly down), then click Login.",
     "The button reads 'Logging...' and is disabled while it runs; a successful retry opens the console."),
    ("PC-L06", "login", "M", "Check /login without a token shows the Webcast ID, Email and Password form",
     "Log out, then open <console>/login.",
     "A Login card with Webcast ID, Email and Password fields and a Login button is shown."),
    ("PC-L07", "login", "H", "Check email and password login with valid credentials opens the console",
     "On /login enter the webcast ID and the email and password of an admin user account (Admin > Users) with access to that webcast. Click Login.",
     "'Login successful' toast; the console for that webcast opens."),
    ("PC-L08", "login", "M", "Check email and password login with an empty field shows 'Please fill in all fields'",
     "Leave each field empty in turn (Webcast ID, Email, Password) and click Login.",
     "'Please fill in all fields' toast each time; no request is sent."),
    ("PC-L09", "login", "H", "Check email and password login with a wrong password shows 'Invalid credentials'",
     "Enter a valid Webcast ID and email with a wrong password. Click Login.",
     "'Invalid credentials' (or the API message) is shown; the user stays on /login."),
    ("PC-L10", "login", "M", "Check email and password login for a different webcast ID is refused",
     "Enter a valid admin user email and password but the ID of a webcast that user has no access to.",
     "Login is refused with an error; no console opens."),
    ("PC-L11", "login", "L", "Check the login email is not case-sensitive",
     "Log in with the email typed in mixed case (e.g. QA.User@Example.com).",
     "Login succeeds the same as with lower case."),
    ("PC-L12", "login", "L", "Check the Login button is disabled and reads 'Logging in...' while signing in",
     "Fill the form and click Login; watch the button. Try clicking it again.",
     "The button is disabled with 'Logging in...' until the reply; only one login request is sent."),
    ("PC-L13", "login", "L", "Check a logged-in user who opens /login is sent to the console",
     "While logged in, open <console>/login.",
     "The user is redirected to the console page."),
    ("PC-L14", "login", "H", "Check opening the console without a login redirects to /login",
     "In a private window open the console root URL.",
     "The user is redirected to /login; no console data is shown."),
    ("PC-L15", "login", "H", "Check Log out from the profile menu ends the session",
     "Click the profile icon > Log out. Then press browser Back and open the console URL again.",
     "The user is logged out and returned to login; Back or the console URL does not show the console."),
    ("PC-L16", "login", "M", "Check an expired API session logs the user out with 'Session expired, please login again'",
     "Log in, then make the access token invalid (wait for expiry or revoke it) and perform any action.",
     "'Session expired, please login again' toast and the user is sent to the login page."),
    ("PC-L17", "login", "L", "Check the Authentication Error page shows the right message and Return to Login works",
     "Open /auth/error?error=AccessDenied, ?error=Verification, ?error=TokenError and with no error. Click Return to Login.",
     "Each shows its own message ('You do not have permission to sign in.', 'The token has expired or has already been used.', 'Invalid or expired token.', generic); the button opens /login."),
    ("PC-L18", "login", "H", "Check a Presenter-role user sees no status, refresh, stream check, backup or role controls",
     "Log in as a user whose Presenter Role is Presenter.",
     "The header shows status, session, webcast, audience, theme and profile only. No Start/End Broadcast, Check Live Stream, Refresh Portal, Push to Backup Stream or Speaker/Producer dropdown. The Speaker view (slides + Q&A) is shown."),
    ("PC-L20", "login", "H", "Check a Producer-role user sees the status, stream check, refresh, backup and role controls",
     "Log in as a user whose Presenter Role is Producer.",
     "The header shows the status action button, Check Live Stream, Refresh Portal, Push to Backup Stream and the Speaker/Producer dropdown."),
    ("PC-L21", "login", "M", "Check logging out and into another session in the same tab shows the new session's data",
     "Log in to session A and note its slides/questions. Log out. In the same tab log in to session B.",
     "All data (status, slides, Q&A, groups) belongs to session B; nothing from session A is shown or changed."),
    ("PC-L22", "login", "M", "Check the console works in the session's default language",
     "Use a session whose default language is not English (e.g. es) with slides uploaded for it. Log in.",
     "Slides, headshots and the current slide are those of the session's default language."),
    ("PC-L23", "login", "M", "Check the admin Presenter Role field saves Presenter and Producer",
     "In admin > Users add a user with Presenter Role = Producer, then edit it to Presenter.",
     "The value is saved each time; the user's console access follows the saved role on next login."),

    # ---------------------------------------------------------------- Header & Session Info
    ("PC-H01", "header", "M", "Check the status indicator shows the right label, icon and colour for each status",
     "View the header while the webcast is in preview, live, postLive and onDemand.",
     "preview: grey target icon; live: green dot and green text; postLive: red check and red text; onDemand: shown clearly. The text names the current status."),
    ("PC-H02", "header", "H", "Check the status updates in real time when it is changed elsewhere",
     "Open the console in two browsers. Change the status from the other console (or admin).",
     "This console's status and buttons change within seconds without a reload."),
    ("PC-H03", "header", "L", "Check the session ID is shortened, shows in full on hover and copies",
     "Look at 'Session:', hover it, click its copy icon and paste.",
     "First 5 characters + '..' are shown; the tooltip shows the full ID; 'Session ID copied to clipboard' toast and the full ID is pasted."),
    ("PC-H04", "header", "L", "Check the webcast title is shortened after 15 characters, shows in full on hover and copies",
     "Use a session with a title longer than 15 characters. Hover 'Webcast:' and click its copy icon.",
     "15 characters + '..' are shown; the tooltip and the clipboard have the full title; 'Webcast title copied to clipboard' toast."),
    ("PC-H05", "header", "M", "Check the audience count in preview adds up the preview viewers of all languages",
     "Status preview. Open the attendee page in 2 browsers (one per language if possible). Wait up to 15 s.",
     "'Audience:' shows the total preview viewers; the tooltip lists each language name with its count."),
    ("PC-H06", "header", "M", "Check the audience count in live counts live viewers and refreshes every 15 seconds",
     "Status live. Add and remove attendee tabs; watch the count for 30 s.",
     "The count follows the live viewers and refreshes about every 15 s without a page reload."),
    ("PC-H07", "header", "L", "Check the audience tooltip shows 'No audience data' when nobody is watching",
     "Status preview with no attendees. Hover 'Audience:'.",
     "Count 0 and the tooltip says 'No audience data'."),
    ("PC-H08", "header", "L", "Check the audience count stops updating after the broadcast ends",
     "Status live with attendees. End the broadcast (postLive), then set On Demand; watch the network and 'Audience:' for 30 s.",
     "No more GET /live-audience requests are sent; 'Audience:' stays as it was and no error is shown. (Stats are kept in the database.)"),
    ("PC-H09", "header", "L", "Check the dark / light theme switch and that it is remembered",
     "Click the moon icon, reload, then click the sun icon.",
     "The console switches to dark, stays dark after reload, and returns to light."),
    ("PC-H10", "header", "L", "Check the profile menu shows the user's name",
     "Click the profile icon.",
     "The menu shows the logged-in user's first and last name and a Log out item."),

    # ---------------------------------------------------------------- Slides (Speaker view)
    ("PC-S01", "slides", "H", "Check the Slider List panel shows for Video + Slides and Audio + Slides webcasts",
     "Log in to a videoSlide session, then to an audioSlide session.",
     "Both show the 'Slider List' panel with the main slide and thumbnails above Q&A."),
    ("PC-S02", "slides", "M", "Check no slide panel shows for Video only and Audio only webcasts",
     "Log in to a video session, then to an audio session.",
     "Only the Q&A panel is shown in the Speaker view."),
    ("PC-S03", "slides", "H", "Check the main slide shows the current live slide and 'Slide n/total'",
     "Open the Speaker view.",
     "The main slide is the slide currently live on the portal; the counter under it shows its position and the total."),
    ("PC-S04", "slides", "H", "Check the Next arrow pushes the next slide to the live stream",
     "With the portal open, click the right arrow on the main slide.",
     "The main slide, highlighted thumbnail and the portal slide all move to the next slide."),
    ("PC-S05", "slides", "M", "Check the Previous arrow pushes the previous slide and is disabled on the first slide",
     "Go to slide 2 and click the left arrow; then look at the left arrow on slide 1.",
     "Slide 1 is pushed live; on slide 1 the left arrow is disabled."),
    ("PC-S06", "slides", "M", "Check the Next arrow is disabled on the last slide",
     "Go to the last slide.",
     "The right arrow is disabled and the slide does not change."),
    ("PC-S07", "slides", "M", "Check the left and right arrow keys change the slide",
     "Click on an empty area of the page, press the Right arrow key, then the Left arrow key.",
     "Each key press pushes the next / previous slide live, the same as the on-screen arrows."),
    ("PC-S08", "slides", "H", "Check clicking a thumbnail pushes that slide live and highlights it",
     "Click thumbnail 4.",
     "Slide 4 becomes the main slide and goes live on the portal; thumbnail 4 has the orange border."),
    ("PC-S09", "slides", "L", "Check the highlighted thumbnail scrolls into view",
     "Use a session with 20+ slides. Move to slide 15 with the arrows.",
     "The thumbnail list scrolls so the highlighted thumbnail is visible."),
    ("PC-S10", "slides", "L", "Check hovering a thumbnail shows an enlarged preview",
     "Hover a thumbnail, then scroll the list, then move the mouse away.",
     "A larger sharp copy of the slide appears over the thumbnail and disappears on scroll and on mouse leave."),
    ("PC-S11", "slides", "H", "Check a slide change made elsewhere shows on this console in real time",
     "Open the console in two browsers. Change the slide in the other one.",
     "This console's main slide and highlighted thumbnail follow within seconds without a reload."),
    ("PC-S12", "slides", "H", "Check a slide change during live sends a cuepoint to the stream",
     "Status live. Change the slide; check the network (PUT /cuepoints) and the attendee player.",
     "A cuepoint with action slideChange and the slide URL is sent; the attendee stream shows the new slide in sync."),
    ("PC-S13", "slides", "M", "Check no cuepoint is sent when the slide is changed outside live",
     "Status preview. Change the slide and watch the network.",
     "The slide changes but no PUT /cuepoints request is sent."),
    ("PC-S14", "slides", "M", "Check full screen shows the current slide, slide counter and audience",
     "Click the full-screen icon on the main slide.",
     "The browser goes full screen with the current slide, 'Slide n/total' and 'Audience: n' with its language tooltip."),
    ("PC-S15", "slides", "M", "Check slide navigation in full screen with buttons and keys",
     "In full screen use the side arrows, then the Left/Right keys, then Esc.",
     "Arrows and keys push the previous/next slide live; no arrow shows on the first/last slide; Esc leaves full screen."),
    ("PC-S16", "slides", "L", "Check the X button and the browser exit both close full screen",
     "Enter full screen and click X. Enter again and exit with the browser (F11/Esc).",
     "Both return to the normal console with no overlay left behind."),
    ("PC-S17", "slides", "M", "Check 'No slides found' shows when the session has no slides",
     "Use a videoSlide session with no slides uploaded.",
     "Main slide and thumbnail list both say 'No slides found' / 'Please upload them in the Admin page before going live.'"),
    ("PC-S18", "slides", "L", "Check a slide image that fails to load shows a placeholder",
     "Use a slide whose image URL is broken.",
     "A grey 'Slide n' placeholder is shown instead of a broken image."),
    ("PC-S19", "slides", "L", "Check the Slider List panel collapses and the choice is remembered",
     "Click the chevron on the Slider List header; reload; click it again.",
     "The slides hide, stay hidden after reload, and show again."),
    ("PC-S20", "slides", "L", "Check a failed slide change shows 'Failed to update slide'",
     "Block PUT .../current-slide in dev tools and click a thumbnail.",
     "'Failed to update slide: ...' toast; the console shows the slide that is really live."),

    # ---------------------------------------------------------------- Take Control
    ("PC-T01", "control", "H", "Check Take Control shows only when take control is enabled for the session",
     "Turn Take Control on in the admin webcast layout and open the console; then turn it off and reload.",
     "On: the 'Take Control' button and the presenting line show. Off: neither shows.",
     "Admin access to the session's webcast layout settings."),
    ("PC-T02", "control", "M", "Check 'No one is presenting' when nobody has control",
     "Take control on, nobody has taken it yet.",
     "The Slider List header says 'No one is presenting' and every user sees 'Take Control'."),
    ("PC-T03", "control", "H", "Check Take Control gives the user control",
     "Click Take Control.",
     "'You have taken control!' toast; the header says '<first name> is presenting now'; the button hides for this user; arrows and thumbnails work."),
    ("PC-T04", "control", "H", "Check a user without control cannot change slides",
     "User B is logged in while user A has control. As B try the arrows, thumbnails, arrow keys and full-screen arrows.",
     "For B the arrows are disabled, other thumbnails are faded with a not-allowed cursor, and no click or key changes the slide."),
    ("PC-T05", "control", "H", "Check taking control moves it from the other presenter in real time",
     "A has control. B clicks Take Control.",
     "Both consoles show '<B> is presenting now' without reload; A loses slide control and sees Take Control again."),
    ("PC-T06", "control", "M", "Check every user can change slides when take control is off",
     "Take control off. Two users change slides.",
     "Both can change slides; no Take Control button or presenting line shows."),
    ("PC-T07", "control", "L", "Check Take Control without a first or last name shows 'Missing user information'",
     "Log in as a user with no last name and click Take Control.",
     "'Missing user information' toast; control is not taken."),
    ("PC-T08", "control", "L", "Check 'Taking Control...' shows while the request runs",
     "Throttle the network and click Take Control.",
     "The button reads 'Taking Control...' and is disabled until the reply."),

    # ---------------------------------------------------------------- Q&A
    ("PC-Q01", "qna", "H", "Check the Q&A list shows the asker, question, priority and status",
     "Submit a question on the portal as an attendee with job title and company. Open the Q&A panel.",
     "The row shows name, email, 'job title - company', the question, priority badge, status 'Unanswered' and the answer/delete actions."),
    ("PC-Q02", "qna", "H", "Check a new attendee question appears in real time",
     "Keep the console open. Submit a question on the portal.",
     "The question appears in Inbox within seconds without reload; Inbox count and 'Answered x/y' update."),
    ("PC-Q03", "qna", "M", "Check the 'Answered x/y' counter",
     "With 3 Inbox questions mark 1 as answered.",
     "The header shows 'Answered 1/3'. Deleted questions are not counted."),
    ("PC-Q04", "qna", "H", "Check marking a question answered and unanswered",
     "Click the check icon on a question, then click it again.",
     "'Question marked as answered' toast, status Answered, teal icon and grey row; second click returns it to Unanswered with a toast."),
    ("PC-Q05", "qna", "H", "Check the answered state is saved and shared",
     "Mark a question answered. Reload, and open the console in a second browser.",
     "The question is Answered after reload and in the other console."),
    ("PC-Q06", "qna", "H", "Check changing the priority to High, Medium and Low",
     "Open the priority badge on a question and pick each value; reload.",
     "Badge colour and label change, 'Priority updated to ...' toast each time, and the value is kept after reload."),
    ("PC-Q07", "qna", "L", "Check a failed status or priority change is rolled back",
     "Block PUT /question/{id}; change status, then priority.",
     "Error toast ('Failed to update question status' / 'Failed to update priority') and the old value is shown again."),
    ("PC-Q08", "qna", "M", "Check Filter by Priority",
     "Have High, Medium and Low questions. Pick High, Medium, Low, All in 'Filter by Priority'.",
     "Only questions of the picked priority show; All shows every question."),
    ("PC-Q09", "qna", "M", "Check Show Unanswered Only",
     "Have answered and unanswered questions. Tick 'Show Unanswered Only', then untick.",
     "Only Unanswered questions show while ticked; all return when unticked."),
    ("PC-Q10", "qna", "M", "Check Sort by Most Recent, Oldest First and Priority",
     "Have 3 questions sent at different times with different priorities. Try each sort.",
     "Most Recent: newest first; Oldest First: oldest first; Priority: High, then Medium, then Low."),
    ("PC-Q11", "qna", "L", "Check filters and sort work together",
     "Pick priority High + Show Unanswered Only + Oldest First.",
     "Only unanswered High questions show, oldest first; the empty message shows when none match."),
    ("PC-Q12", "qna", "H", "Check deleting a question moves it to the Deleted tab",
     "Click the bin icon; check the dialog; click Cancel; repeat and click 'Move to Deleted'.",
     "The dialog names the asker and quotes the question. Cancel keeps it in Inbox. 'Move to Deleted' gives 'Question moved to deleted', it leaves Inbox and shows in Deleted; counts update."),
    ("PC-Q13", "qna", "M", "Check reinstating a deleted question",
     "In Deleted click the reinstate icon.",
     "'Question reinstated to inbox' toast; the question is back in Inbox with its status and priority."),
    ("PC-Q14", "qna", "L", "Check a deleted question cannot be answered or reprioritised",
     "Open the Deleted tab.",
     "Rows only have the reinstate action; the priority badge is disabled."),
    ("PC-Q15", "qna", "H", "Check a deleted question stays deleted after reload in the same browser only",
     "Delete a question. Reload. Then open the console as another user or in another browser.",
     "After reload it is still in Deleted. In the other browser it is still in Inbox: delete is kept only in the browser it was done in (by design, 14 Dec 2026)."),
    ("PC-Q16", "qna", "M", "Check the Inbox and Deleted tab counts",
     "Delete 2 of 5 questions.",
     "'Inbox (3)' and 'Deleted (2)'."),
    ("PC-Q17", "qna", "L", "Check the empty messages of Inbox and Deleted",
     "Session with no questions; open both tabs.",
     "'No questions in inbox' and 'No deleted questions'."),
    ("PC-Q18", "qna", "L", "Check the Q&A panel collapses and the choice and tab are remembered",
     "Collapse the panel and reload; expand; open Deleted and reload.",
     "The panel stays collapsed after reload; the Deleted tab stays selected after reload."),
    ("PC-Q19", "qna", "M", "Check a question is not listed twice when it arrives in real time",
     "Keep the console open, submit a question on the portal, then let the list refetch (switch tabs / wait).",
     "The question appears once."),

    # ---------------------------------------------------------------- Webcast Status Control
    ("PC-W01", "status", "H", "Check Start Broadcast takes the webcast from preview to live",
     "Status preview. Click the green 'Start Broadcast'. Read the dialog and click Continue.",
     "Dialog 'Start Broadcast' / 'Are you sure you want to start the broadcast?'. After Continue the status is live, the button turns red 'End Broadcast', and the portal goes live."),
    ("PC-W02", "status", "M", "Check Cancel in the status dialog keeps the status",
     "Click the status button and then Cancel (and also close with Esc).",
     "The dialog closes and the status does not change."),
    ("PC-W03", "status", "H", "Check End Broadcast takes the webcast from live to postLive",
     "Status live. Click 'End Broadcast' and Continue.",
     "Dialog 'Stop Broadcast'. Status becomes postLive; 'Go Preview' and 'On Demand' buttons show; the portal shows the post-live state."),
    ("PC-W04", "status", "M", "Check Go Preview takes the webcast from postLive back to preview",
     "Status postLive. Click 'Go Preview' and Continue.",
     "Dialog 'Go to Preview'. Status becomes preview and the button reads 'Start Broadcast'."),
    ("PC-W05", "status", "H", "Check On Demand takes the webcast from postLive to onDemand",
     "Status postLive. Click 'On Demand' and Continue.",
     "Dialog 'Set to On Demand'. Status becomes onDemand; the portal plays the on-demand video."),
    ("PC-W06", "status", "M", "Check On Demand offers only Go Preview and it takes the webcast to preview",
     "Status onDemand. Look at the header action buttons; click 'Go Preview' and Continue.",
     "Only 'Go Preview' is offered (no Start/End Broadcast, no On Demand). After Continue the status is preview."),
    ("PC-W07", "status", "H", "Check a status change reaches the portal and other consoles in real time",
     "Open the portal and a second console. Change the status.",
     "Both follow within seconds without reload."),
    ("PC-W08", "status", "M", "Check Continue sends only one status change",
     "Throttle the network; click Continue twice fast.",
     "Continue is disabled while saving and only one PUT /status is sent."),
    ("PC-W09", "status", "L", "Check a failed status change shows an error",
     "Block PUT /status and confirm a change.",
     "'Webcast status updated failed' toast; the status does not change."),
    ("PC-W10", "status", "L", "Check On Demand is disabled while the on-demand status loads",
     "Status postLive with a slow network; look at 'On Demand' right after load.",
     "It is greyed out and not clickable until the on-demand status has loaded."),

    # ---------------------------------------------------------------- Role & Views
    ("PC-R01", "role", "H", "Check the role dropdown switches between Speaker and Producer views",
     "Pick Producer, then Speaker in the dropdown next to the theme icon.",
     "Speaker: Slider List + Q&A. Producer: Groups + Live Page Control (+ slide list for slide webcasts). The selected item is highlighted."),
    ("PC-R02", "role", "H", "Check the Producer view shows On-Demand Playback instead of Groups after the broadcast",
     "Producer view; set status postLive, then onDemand.",
     "Groups is replaced by 'On-Demand Webcast Playback'; Live Page Control stays."),
    ("PC-R03", "role", "L", "Check the chosen view is remembered after reload",
     "Pick Producer and reload.",
     "Producer view is still selected."),
    ("PC-R04", "role", "M", "Check the Producer view shows the slide list only for slide webcasts",
     "Producer view in a videoSlide, audioSlide, video and audio session.",
     "The right-hand slide list shows for videoSlide and audioSlide only."),

    # ---------------------------------------------------------------- Live Stream Check
    ("PC-C01", "streamcheck", "H", "Check Check Live Stream plays the live stream",
     "Encoder streaming to the primary ingest. Click the red radio icon.",
     "'Live Stream Check' dialog with 'Fetching stream information...' then the live video playing with sound and the stream URL shown."),
    ("PC-C02", "streamcheck", "M", "Check 'No Streams Available' when no live stream is set up",
     "Session with no live stream URL. Open Check Live Stream.",
     "'No Streams Available' / 'No live streams are configured for this session...'"),
    ("PC-C03", "streamcheck", "M", "Check 'No Live Stream Found' and Retry when the encoder is off",
     "Stream URL set but encoder stopped. Open the dialog; start the encoder; click Retry.",
     "'No Live Stream Found' with Retry; after Retry the stream plays."),
    ("PC-C04", "streamcheck", "M", "Check Picture-in-Picture keeps the stream playing after the dialog closes",
     "Stream playing. Click 'Picture-in-Picture'. Then Exit PiP.",
     "A floating window plays the stream and the dialog closes; the console stays usable; Exit PiP closes the floating window."),
    ("PC-C05", "streamcheck", "L", "Check closing the dialog stops the stream",
     "Stream playing without PiP. Close the dialog.",
     "Video and sound stop."),
    ("PC-C06", "streamcheck", "H", "Check Live Stream Check plays the primary stream of the session's default language",
     "Session whose default language is es, with en and es live streams. Open Check Live Stream.",
     "The es primary stream URL is shown and plays (always the default language, never a fixed English stream)."),

    # ---------------------------------------------------------------- Refresh Portal
    ("PC-P01", "refresh", "H", "Check Refresh Portal reloads the session page for every attendee",
     "Click the refresh icon, read the warning, click Continue.",
     "Warning 'This will refresh the session page on the portal for all connected users...'. 'Refresh command sent' toast; every open attendee page of this session reloads (within ~30 s)."),
    ("PC-P02", "refresh", "M", "Check Cancel on Refresh Portal sends nothing",
     "Click the refresh icon and Cancel.",
     "No attendee page reloads."),
    ("PC-P03", "refresh", "M", "Check Refresh Portal affects only this session",
     "Open attendee pages of this session and of another session. Send Refresh.",
     "Only this session's pages reload."),

    # ---------------------------------------------------------------- Push to Backup Stream
    ("PC-B01", "backup", "M", "Check the backup dialog offers Standard and External backup with Standard preselected",
     "Click the amber server icon.",
     "'Push to Backup Stream' dialog with 'Standard Backup' (selected) and 'External Platform Backup'; Cancel and 'Confirm Backup'."),
    ("PC-B02", "backup", "H", "Check Standard Backup switches all attendees to the backup stream",
     "Backup stream set up in admin. Pick Standard Backup and Confirm.",
     "'Backup stream activated for all participants'; primary and backup are swapped; attendee pages reload within 0-30 s and play the backup stream."),
    ("PC-B03", "backup", "M", "Check Confirm is disabled for External backup until a URL is entered",
     "Pick External Platform Backup.",
     "A URL field appears with focus; 'Confirm Backup' is disabled while it is empty."),
    ("PC-B04", "backup", "M", "Check an http:// external URL is rejected",
     "Enter http://streamstudio.world-television.com/x and Confirm.",
     "'Invalid URL' under the field and as a toast; nothing is sent."),
    ("PC-B05", "backup", "H", "Check an external URL on a domain that is not allowed is rejected",
     "Try https://example.com, https://evil-wtvse.com, https://wtvse.com.evil.com.",
     "Each gives 'Invalid URL'; nothing is sent."),
    ("PC-B06", "backup", "H", "Check the allowed external backup URLs are accepted",
     "Try https://streamstudio.world-television.com/a, https://x.streamstudio.world-television.com/a, https://wtvse.com/a, https://live.wtvse.com/a, https://backup.wtvglobal.com/event_1/index.html.",
     "Each opens the 'Confirm External Redirect' dialog."),
    ("PC-B07", "backup", "M", "Check backup.wtvglobal.com only accepts /<name>/index.html",
     "Try https://backup.wtvglobal.com/, /event/other.html, /a/b/index.html and https://x.backup.wtvglobal.com/event/index.html.",
     "All are rejected with 'Invalid URL'."),
    ("PC-B08", "backup", "H", "Check the external redirect confirmation and redirect",
     "Enter an allowed URL and Confirm. Check the dialog; Cancel; Confirm again and click 'Yes, Redirect All'.",
     "The confirmation shows the URL. Cancel returns without sending. 'Yes, Redirect All' gives 'Redirecting all participants to external platform' and every attendee page opens the URL."),
    ("PC-B09", "backup", "L", "Check the URL error clears when typing and Cancel resets the dialog",
     "Get 'Invalid URL', type a character, then Cancel and reopen.",
     "The error clears on typing; after reopening Standard is selected and the URL is empty."),
    ("PC-B10", "backup", "L", "Check a failed backup shows an error",
     "Block PUT /streams/swap and confirm Standard Backup.",
     "'Failed to activate backup stream. Please try again.'; the dialog stays open."),
    ("PC-B11", "backup", "M", "Check Live Stream Check plays the new primary after a Standard Backup",
     "After PC-B02 open Check Live Stream.",
     "The stream URL shown is the former backup URL and it plays."),

    # ---------------------------------------------------------------- Groups
    ("PC-G01", "groups", "M", "Check the Group panel lists title, slide, headshot and message",
     "Have groups with different content. Open the Producer view.",
     "Each row shows the title (or 'No title'), slide thumbnail, round headshot, message and Push / Edit / Delete buttons."),
    ("PC-G02", "groups", "H", "Check adding a group with a title, slide and text",
     "videoSlide session. Click 'Add new Group'; enter title, pick a slide, enter text; click 'Add Group'.",
     "The modal closes and the new group is listed with that content; it is kept after reload."),
    ("PC-G03", "groups", "M", "Check an empty group cannot be saved",
     "Open Add new Group and click 'Add Group' without entering anything.",
     "'At least one field is required!' and nothing is saved."),
    ("PC-G04", "groups", "H", "Check the group pickers match the webcast type",
     "Open Add new Group in videoSlide, audioSlide, audio and video sessions.",
     "videoSlide: slides only; audioSlide: slides and headshots; audio: headshots only; video: title and text only."),
    ("PC-G05", "groups", "L", "Check clicking the selected slide or headshot again unselects it",
     "Pick a slide, click it again; same for a headshot.",
     "The highlight goes away and nothing is selected."),
    ("PC-G06", "groups", "L", "Check the slide and headshot carousel arrows wrap around",
     "Click the right arrow past the last slide, and the left arrow before the first.",
     "The carousel moves one item each click and wraps to the other end."),
    ("PC-G07", "groups", "H", "Check editing a group",
     "Click Edit on a group. Change title, slide and text; click 'Update Group'.",
     "The modal opens with the saved values and the saved slide centred. After update the row shows the new values, also after reload."),
    ("PC-G08", "groups", "M", "Check removing the slide or headshot from a group in Edit",
     "Edit a group that has a slide; click the selected slide to unselect it; Update.",
     "The group is saved without a slide: the row shows no slide, also after reload. Same for removing the headshot."),
    ("PC-G09", "groups", "H", "Check deleting a group",
     "Click Delete; check the dialog; Cancel; then Delete again and confirm.",
     "The dialog shows the group's content and 'This action cannot be undone'. Cancel keeps it; Delete removes it from the list and after reload."),
    ("PC-G10", "groups", "H", "Check pushing a group to the live page",
     "Portal open. Click Push on a group; check the dialog; click Push.",
     "The dialog shows the group's content. After Push the group's slide/headshot/text show on the attendee page."),
    ("PC-G11", "groups", "L", "Check Cancel on Push sends nothing",
     "Click Push and Cancel.",
     "Nothing changes on the portal."),
    ("PC-G12", "groups", "L", "Check the Group panel collapses and the choice is remembered",
     "Click the Group chevron; reload.",
     "The table hides and stays hidden after reload."),
    ("PC-G13", "groups", "L", "Check Add / Update are disabled while saving",
     "Throttle the network; click 'Add Group' twice.",
     "The button is disabled while saving; only one group is created."),

    # ---------------------------------------------------------------- Live Page Control
    ("PC-V01", "lpc", "M", "Check the Live Page Control switches show the saved state",
     "Open Live Page Control.",
     "Q&A, Slider List and Downloads switches match the session's current settings."),
    ("PC-V02", "lpc", "H", "Check the Q&A switch shows and hides Q&A on the live page in real time",
     "Turn Q&A off, then on.",
     "The Q&A module disappears from and reappears on the attendee page without reload."),
    ("PC-V03", "lpc", "H", "Check the Slider List switch shows and hides the slide list on the live page",
     "Turn Slider List off, then on.",
     "The attendee slide list hides and shows without reload."),
    ("PC-V04", "lpc", "H", "Check the Downloads switch shows and hides downloads on the live page",
     "Turn Downloads off, then on.",
     "The attendee Downloads module hides and shows without reload; on the console the file list hides/shows."),
    ("PC-V05", "lpc", "M", "Check a switch changed on another console updates here",
     "Two producer consoles. Change a switch on one.",
     "The other console's switch follows without reload."),
    ("PC-V06", "lpc", "M", "Check the download files are listed per language with Push to Live",
     "Downloads on; session has download files in two languages.",
     "Every file is listed by name with a 'Push to Live' button."),
    ("PC-V07", "lpc", "H", "Check Push to Live sends a download file to the attendees",
     "Click 'Push to Live' on a file.",
     "The button reads 'Pushing...' and is disabled; then the file shows in the attendee Downloads tab of that language without reload."),
    ("PC-V08", "lpc", "L", "Check 'No download files available'",
     "Downloads on; session has no download files.",
     "'No download files available'."),
    ("PC-V09", "lpc", "L", "Check the load error and Retry",
     "Block GET /live_page_control and open the panel; unblock and click Retry.",
     "'Failed to load controls' with the reason and Retry; Retry loads the switches."),
    ("PC-V10", "lpc", "L", "Check a switch is disabled while it saves",
     "Throttle the network and flip a switch.",
     "That switch is disabled until the save returns."),
    ("PC-V11", "lpc", "L", "Check the Live Page Control panel collapses and the choice is remembered",
     "Click its chevron; reload.",
     "It stays collapsed after reload."),

    # ---------------------------------------------------------------- Producer Slide List
    ("PC-N01", "thumbs", "H", "Check clicking a thumbnail in the Producer view pushes that slide live",
     "Producer view, portal open. Click a thumbnail in the right-hand list.",
     "That slide gets the orange border and goes live on the portal; a cuepoint is sent if the status is live."),
    ("PC-N02", "thumbs", "M", "Check the Producer slide list follows take control",
     "Take control on and held by another user. Click thumbnails in the Producer view.",
     "Thumbnails are faded and clicking them does not change the slide."),
    ("PC-N03", "thumbs", "M", "Check the Producer slide list follows slide changes made elsewhere",
     "Change the slide from a Speaker console.",
     "The highlighted thumbnail in the Producer view follows without reload."),

    # ---------------------------------------------------------------- On-Demand Playback
    ("PC-D01", "vod", "M", "Check 'On demand video is being processed' right after the broadcast",
     "End a broadcast that had a live stream. Open the Producer view.",
     "'On-Demand Webcast Playback' shows 'On demand video is being processed'."),
    ("PC-D02", "vod", "H", "Check the recording appears by itself when processing finishes",
     "Keep the console open after PC-D01 until the recording is ready.",
     "The player appears with the recording without reload."),
    ("PC-D03", "vod", "H", "Check the player plays the selected recording",
     "Recordings exist. Press play.",
     "The video plays with controls; no loading overlay stays on top."),
    ("PC-D04", "vod", "M", "Check switching recordings in the recording dropdown",
     "Session with 2+ recordings. Pick another recording.",
     "The player loads the picked recording from the start; the recording that is set for on demand has the 'On Demand' badge."),
    ("PC-D05", "vod", "M", "Check the language dropdown loads each language's recordings and captions",
     "Session with default + additional languages. Switch language.",
     "The dropdown lists the session's languages by name; recordings, captions state and buttons follow the picked language."),
    ("PC-D06", "vod", "H", "Check Set for On Demand sets the selected recording for that language",
     "Pick a recording and click 'Set for On Demand'; set status onDemand; open the portal in that language.",
     "'Setting Up...' then the 'On Demand' badge moves to that recording; the portal plays it."),
    ("PC-D07", "vod", "L", "Check Set for On Demand is disabled when there is nothing to set",
     "Status onDemand and the language has no recordings.",
     "'Set for On Demand' is disabled."),
    ("PC-D08", "vod", "M", "Check Download Video downloads the selected recording",
     "Click 'Download Video'.",
     "The recording's file downloads with its file name and plays locally."),
    ("PC-D09", "vod", "L", "Check Download Video is disabled when there is no recording",
     "Language with no recordings.",
     "'Download Video' is disabled."),
    ("PC-D10", "vod", "H", "Check Upload Video uploads a recording with progress",
     "Click 'Upload Video' and pick a 300 MB+ mp4.",
     "'Uploading...' with 'Video upload is in progress (n%)' and a progress bar; 'Video uploaded successfully!'; the video is listed and plays."),
    ("PC-D11", "vod", "M", "Check an uploaded video goes to the selected language",
     "Switch to the second language and upload a video.",
     "The video is listed only under that language."),
    ("PC-D12", "vod", "M", "Check leaving during an upload warns and can be cancelled",
     "During an upload press F5 / Ctrl+R / browser Back. Click 'Stay on Page'; do it again and click 'Leave Anyway'.",
     "'Upload in Progress' dialog with the %. Stay keeps uploading; Leave Anyway cancels the upload and reloads; no half video is listed."),
    ("PC-D13", "vod", "L", "Check a failed upload shows an error and can be retried",
     "Cut the network during an upload.",
     "An error toast; the button returns to 'Upload Video'; a new upload works."),
    ("PC-D14", "vod", "H", "Check uploading a WebVTT captions file",
     "Click 'Upload Captions (EN)' and pick a valid .vtt.",
     "'Captions uploaded for English'; a 'Captions uploaded' badge and a bin icon show; the button reads 'Replace Captions (EN)'."),
    ("PC-D15", "vod", "M", "Check a captions file that is not .vtt is rejected",
     "Pick a .srt or .txt file.",
     "'Please select a .vtt (WebVTT) captions file'; nothing is uploaded."),
    ("PC-D16", "vod", "M", "Check a .vtt file without the WEBVTT header is rejected",
     "Pick a .vtt whose first line is not WEBVTT.",
     "'Invalid captions file: missing WEBVTT header'; nothing is uploaded."),
    ("PC-D17", "vod", "M", "Check Replace Captions replaces the file",
     "With captions uploaded, use 'Replace Captions' with a different .vtt.",
     "The new captions are used in the on-demand player."),
    ("PC-D18", "vod", "M", "Check removing captions for one language",
     "Click the bin icon; read the dialog; Cancel; then 'Remove Captions'.",
     "The dialog names the language. Cancel keeps them; Remove gives 'Captions removed for <language>', the badge goes, other languages keep theirs."),
    ("PC-D19", "vod", "H", "Check attendees see the uploaded captions in the on-demand player",
     "Captions uploaded for EN; status onDemand; open the portal in English and turn on captions.",
     "The captions show in sync with the video; a language without captions offers none."),
    ("PC-D20", "vod", "L", "Check the On-Demand Playback panel collapses and the choice is remembered",
     "Click its chevron; reload.",
     "It stays collapsed after reload."),
]

UI_KEYS = {"PC-H03", "PC-H04", "PC-H09", "PC-S10", "PC-S19", "PC-Q18", "PC-R03", "PC-G06", "PC-G12", "PC-V11", "PC-D20"}


def p(*paragraphs):
    return "".join("<p>{}</p>".format(text) for text in paragraphs)


def build_cases():
    out = []
    for row in CASES:
        key, sec, prio, title, steps, expected = row[:6]
        pre = list(SECTIONS[sec][2]) + list(row[6:])
        out.append((sec, key, {
            "title": title,
            "type_id": TYPE_USABILITY if key in UI_KEYS else TYPE_FUNCTIONAL,
            "priority_id": PRIORITY[prio],
            "refs": key,
            "custom_preconds": p(*pre),
            "custom_steps": p(steps),
            "custom_expected": p(expected),
        }))
    return out


def get_list(url, user, key, endpoint, field):
    data = call(url, user, key, endpoint)
    return data.get(field, data) if isinstance(data, dict) else data


def ensure_sections(url, user, key):
    existing = {(s["parent_id"], s["name"]): s["id"]
                for s in get_list(url, user, key, f"get_sections/{PROJECT_ID}&suite_id={SUITE_ID}", "sections")}
    ids = {}
    for k, (parent, name, _) in SECTIONS.items():
        sid = existing.get((parent, name))
        if sid is None:
            sid = call(url, user, key, f"add_section/{PROJECT_ID}",
                       {"suite_id": SUITE_ID, "parent_id": parent, "name": name})["id"]
            print(f"  + section {sid}  {name} (under {parent})")
        ids[k] = sid
    return ids


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="Print and send nothing.")
    parser.add_argument("--map", action="store_true", help="Print key -> case id as JSON.")
    args = parser.parse_args()
    cases = build_cases()
    keys = [c[1] for c in cases]
    assert len(keys) == len(set(keys)), "duplicate case key"

    if args.dry_run:
        last = None
        for sec, k, c in cases:
            if sec != last:
                parent, name, _ = SECTIONS[sec]
                print(f"\n{'Presenter' if parent == PRESENTER else 'Producer'} > {name}")
                last = sec
            print(f"  {k:7} P{c['priority_id']}  {c['title']}")
        print(f"\n{len(cases)} case(s) in {len(SECTIONS)} sub-section(s). --dry-run: nothing was sent to TestRail.")
        return

    url, user, key = load_credentials()
    section_ids = ensure_sections(url, user, key)
    titles = {}
    mapping = {}
    for sec, k, c in cases:
        sid = section_ids[sec]
        if sid not in titles:
            titles[sid] = {x["title"]: x["id"] for x in get_list(
                url, user, key, f"get_cases/{PROJECT_ID}&suite_id={SUITE_ID}&section_id={sid}", "cases")}
        if c["title"] in titles[sid]:
            cid = titles[sid][c["title"]]
            if not args.map:
                print(f"  skip (exists) C{cid}  {c['title']}")
        elif args.map:
            continue
        else:
            cid = call(url, user, key, f"add_case/{sid}", {"template_id": TEMPLATE_TEXT, **c})["id"]
            print(f"  C{cid}  {k}  {c['title']}")
        mapping[k] = cid
    if args.map:
        print(json.dumps(mapping, indent=1))


if __name__ == "__main__":
    main()
