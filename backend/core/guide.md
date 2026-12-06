Echo user guide
How the Echo website works and how to use each part of it.

What Echo is
Echo is Kestrel Labs' organizational memory. It keeps the company's documents, such as meeting notes, emails, tickets, reports, postmortems and decision records, and remembers the decisions, problems, fixes and lessons inside them.
You can ask Echo questions in plain language, and every answer shows the exact sentences it came from.
When a new document arrives, Echo checks it against what the team already decided, fixed and learned, and points out anything related. These findings are called echoes.

The three pages
The top bar has three pages: Library, Ask and Echo.
Library is where you add knowledge and browse every document in memory.
Ask is a chat where you ask questions about anything in memory.
Echo shows the echoes Echo found, decisions waiting for review, unanswered questions, Draft Check and Decision history.

Adding knowledge
Adding knowledge needs writer mode.
In the Library, go to Feed the memory. Paste text or upload a file, give it a title, a source type and a project, and optionally the date it was written, then choose Add and check memory.
You can also add a file from the Ask chat: attach it with the paperclip, check the title, project and type, then choose Add to memory.
Files can be PDF, plain text or Markdown up to 200 MB, emails saved as .eml files, and meeting transcripts saved as .vtt or .srt files. Pasted text can be up to 20,000 characters. A very large file is stored and searchable in full, but Echo reads facts (decisions, issues, lessons) only from its first 60,000 characters.
Adding a document usually takes 15 to 25 seconds. Echo reads it, records the decisions, problems, fixes, lessons and events in it, and then checks them against memory.
The same file cannot be added twice; Echo says where the existing copy is.

Finding documents
The Library has a search box above the documents. Type a word, a name, a decision or an ID, and the list shows only the documents that contain it, best match first, with the matching words highlighted.
Each search result shows the passage that matched and the facts Echo recorded from that document, such as a decision, a fix or a lesson, so you can see why the document matters without opening it.
Search finds exact words. To ask about meaning, for example "why did we choose PostgreSQL?", use Ask; when a search finds nothing, Ask Echo instead asks the same words in the chat panel.
Press Esc or choose Clear search to see every document again.

Folders
Documents are filed into folders automatically: one folder for each project, such as Atlas or Company-wide, and one for each type, such as Meetings, Emails, Reports or Decision records. Each folder shows how many documents it holds.
Choose a folder to see only its documents. A project folder and a type folder can be combined, for example Atlas and Meetings. Choose All documents to see everything again.
Search works inside the open folder.
A document goes into its folders from the project and type chosen when it was added.

Projects
Every document belongs to one project, such as Atlas, Beacon, Comet, Platform or Sales. Choose All for company-wide material such as policies or security reviews. You can also type a new project name.
The project helps search and helps Echo judge whether an earlier decision applies to the new document. A fix or lesson from another project can still be shown, because finding knowledge across teams is the point.

Asking questions
Type a question in the Ask box and press Enter or the arrow button.
Echo reads the documents in memory and replies in a few plain sentences. Under the answer, Sources lists the documents it used, tagged S1, S2 and so on. Select a source tag to see the exact quote and the passage around it, or open the full document with the quote highlighted.
Show the evidence lists each point of the answer with its quotes.
Understood as shows how Echo read your question. Follow-up questions such as "who was involved?" are understood from the earlier conversation.
New conversation starts again without the earlier questions.
If memory does not answer a question, Echo says so instead of guessing, and the question is added to Unanswered questions on the Echo page.
An answer can also be partial, when only part of the question is answered, or conflicting, when documents disagree and memory does not say which one holds.

Ask from any page
The Ask Echo button at the bottom right opens a chat panel on every page. You can also press the / key to open it and Esc to close it.
On a document page, a question such as "summarize this" or "what does this decide?" is about that document.
The panel shares its conversation with the Ask page; the expand button opens the full Ask page.

Echoes
An echo is something already in memory that matters to a new document.
A possible conflict means the new document disagrees with a decision memory holds.
A past decision means an earlier decision already covers the new topic.
A potential solution means a similar problem was fixed before.
A related lesson means the team learned something relevant before.
Each echo explains why it is relevant, shows the evidence from both documents, and lists what still applies and what to check. Writers can mark an echo Useful or Dismiss it.

Forgotten knowledge discovery
Echo surfaces knowledge people have forgotten they had, without being asked. Every time a document is added, Echo compares its problems, decisions and changes with everything in memory, across all projects and documents, and shows the matches as echoes.
For example, when a team reports a technical issue, Echo can find a fix another team documented months earlier in an unrelated project report.
Each echo card shows where the knowledge came from and how old it is, for example "From project Orion · 3 months earlier", explains why it matters now, and links to the exact quote in the original document.
Ask does the same: under an answer, "You may have forgotten" lists past knowledge connected to the documents the answer used, even when the question did not ask for it.

Decision reviews
A newer document never replaces a decision on its own. When a new document may change or contradict a decision, Echo puts it in Decision reviews, and a person in writer mode confirms or dismisses it.
A confirmed change marks the older decision as superseded, and both versions stay in memory.

Decision history
Decision history shows how a decision changed over time, oldest first, with each version marked current, superseded, completed or pending review.

Draft Check
Draft Check checks a draft decision, plan or ticket against memory before you publish it. Paste the text and choose Check against memory. Nothing is saved. Draft Check needs writer mode, because each check uses the AI.

Writer mode
Anyone with the link can read documents and ask questions.
Writer mode is needed to add documents, delete documents, run Draft Check, confirm or dismiss reviews, and mark echoes useful or dismissed.
There are two ways to turn it on: enter the writer passcode, or open a team invite link.
To use the passcode, choose Writer mode in the top bar, or type "turn on writer mode" in the Ask chat, and enter it. The passcode is checked by the server and kept only in that browser tab; closing the tab turns writer mode off.

Team invite links
A team invite link turns writer mode on in one click, without typing the passcode. It is the easiest way to give the whole team access.
To get one, turn on writer mode, choose Writer mode on in the top bar, then choose Copy team invite link, and share the link in the team's own chat or email.
Whoever opens the link gets writer mode in that browser tab. The key is removed from the address bar straight away, so it does not stay on screen.
Share invite links only inside the organization: anyone who has the link can change memory.
To cancel every invite link, an administrator changes TEAM_INVITE_KEY, or the writer passcode, in the server settings. Old links then stop working.
To turn writer mode off, choose Writer mode on in the top bar, then Turn off writer mode.

Documents
Open a document from the Library to read its full text with the knowledge Echo recorded from it, each item linked to its exact sentence, and the related items in other documents. Writers can delete a document from its page.

Not connected
If Echo cannot reach its server, a yellow banner says Not connected and the pages show sample data; nothing is saved. Open Echo from its own address and choose Try again.

Limits and safety
All the company data in this demo is fictional.
Echo answers only from what is in memory and its own guide, and every point in an answer must quote its source word for word; points whose quotes cannot be found are left out.
Questions can be up to 500 characters, and each visitor can ask about 20 questions a minute.
