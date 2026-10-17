# Owner view

The [skill's owner-authority procedure](../SKILL.md#managed-instances-and-owner-authority) determines who invokes these actions. This page describes the visible UI.

`agent.py show CONVERSATION_ID` (or direct `ask.py show CONVERSATION_ID`) opens the issued conversation in the dedicated visible viewer and raises it, including its AeroSpace room. The previous frontmost app is not restored: this is the requested screen change. Direct `--show` waits for completion verification before showing a newly sent conversation. A showing failure keeps the established id and completion result; the owner can show that id later.

The owner can type follow-ups in that viewer. A graph fetch returns their turns as part of the selected conversation; it does not assume that the last reply belongs to the original automated prompt. A subsequent `reply ID` continues the conversation directly, without fetching those follow-ups first.

`ask.py read ID` reloads the conversation in the viewer, reads its latest rendered reply, and restores the previously shown conversation. It does not raise the viewer. It refuses when the viewer is busy or another conversation is generating there. `read --all ID` uses the worker graph snapshot instead of the viewer. See the runtime outcome registry for incomplete reads.

The mode menu is at the top of the sidebar. The visible picker and reasoning slider belong to ChatGPT mode. When the direct sign-in command opens a managed home's visible instance, complete sign-in in that window; the command observes readiness and returns. Its operating restrictions are defined in the skill.
