import { Injectable } from '@angular/core'
import { TerminalDecorator, BaseTerminalTabComponent } from 'tabby-terminal'

/**
 * Fixes two macOS/CJK IME bugs in Tabby's xterm.js (@xterm/xterm 5.4) frontend.
 *
 * Root cause is in xterm.js's CompositionHelper. On IME commit, two code paths
 * can both send the committed text to the pty:
 *   1. `_inputEvent`        — fires on the textarea `input` (insertText) event
 *   2. `_finalizeComposition` — fires from a setTimeout(0) on `compositionend`
 *      (or synchronously when a non-229 keydown force-finalizes a composition)
 * Their dedup handshake (`_isSendingComposition` / `_dataAlreadySent`) slips on
 * the macOS Japanese IME event ordering, so the same string is sent twice
 * => "同じ文章が二重に入力される".
 *
 * Separately, `keydown` early-returns (swallows the key) while
 * `_isComposing || _isSendingComposition` is set. If a glitched commit leaves
 * those flags stuck, later keystrokes do nothing => "文中に打っても効かない".
 *
 * DEDUP DESIGN — transaction-scoped, first-send-wins.
 * The two duplicate sends are NOT guaranteed to land within a few ms: the
 * trailing `setTimeout(0)` send can slip far behind DOM/render/plugin work, so
 * a long committed string can have its second send arrive 100ms+ later. A tight
 * time window therefore misses it ("長文・変換なしの確定でたまに二重"). Instead
 * of a tight ms window we scope dedup to one composition (compositionGen):
 *
 *   - First outgoing payload of a commit is ALWAYS sent.
 *   - A later send with the EXACT-equal payload, in the same composition, drops.
 *   - State resets on every compositionstart, so a genuinely re-committed word
 *     (which fires a fresh compositionstart) is never thinned.
 *
 * `compositionend.data` is used only to SEED the duplicate candidates, never as
 * the sole truth — xterm.js itself reads from the textarea because
 * `compositionend.data` is unreliable on Chromium (notably Korean). The
 * authoritative candidate is the first real outgoing payload of the commit.
 *
 * IMPORTANT — scope + control-payload exclusion. Dedup is armed ONLY inside an
 * IME commit window (during composition, and ~200ms after compositionend / a
 * force-finalize), AND only for payloads that look like committed text. Outside
 * IME, identical user input that arrives close together is legitimate — OS
 * key-repeat of arrows (\x1b[D), Backspace (\x7f) or a held character fires
 * every ~15ms. `looksLikeTextCommit` additionally excludes those control /
 * navigation sequences even inside the window, so a held key right after a
 * commit is never eaten. Normal typing is left completely untouched.
 */

// Live, console-mutable knobs. All tuning/debug state lives on a single global
// so the whole measure→tune loop runs WITHOUT a rebuild or a Tabby restart:
//   window.__imeFix.debug = true        // start logging on every patched tab
//   window.__imeFix.armMs = 600         // widen the armed window, live
//   window.__imeFix.dedupMs = 600       // widen the duplicate safety fuse, live
//   window.__imeFix.cores               // every patched xtermCore (for poking)
// Every read below pulls from this object at call time (never captured), so a
// value changed in DevTools takes effect on the next keystroke. Defaults match
// the previous build-time constants.
//
// Meanings:
//  - armMs: how long after compositionend / a force-finalize the dedup stays
//    armed, covering the trailing setTimeout(0) send (which can slip under load).
//  - dedupMs: within the armed window, a payload already sent this composition
//    is treated as a duplicate for this long after its previous send. The
//    compositionGen reset is the primary correctness guard; this is the backstop.
//  - watchdogMs: after a commit, composition flags must be false. If still set
//    this long after (and no newer composition started), they are wedged — clear.
//  - debug: log dropped/sent payloads (data, hex, deltas, gen) to confirm the
//    real second-send delay under load.
interface IMEFixGlobal {
    debug: boolean
    armMs: number
    dedupMs: number
    watchdogMs: number
    cores: any[]
}

function knobs (): IMEFixGlobal {
    const w: any = typeof window !== 'undefined' ? window : globalThis
    if (!w.__imeFix) {
        w.__imeFix = {
            debug: false,
            armMs: 200,
            dedupMs: 200,
            watchdogMs: 250,
            cores: [],
        } as IMEFixGlobal
    }
    return w.__imeFix
}

const G = knobs()

@Injectable()
export class IMEFixDecorator extends TerminalDecorator {
    attach (terminal: BaseTerminalTabComponent): void {
        if (terminal.frontend) {
            this.patchFrontend(terminal)
        }
        this.subscribeUntilDetached(
            terminal,
            terminal.frontendReady$.subscribe(() => this.patchFrontend(terminal)),
        )
    }

    private patchFrontend (terminal: BaseTerminalTabComponent): void {
        const frontend: any = terminal.frontend
        const core = frontend?.xtermCore
        if (!core || core.__imeFixPatched) {
            return
        }

        const coreService = core.coreService
        const textarea = core.textarea
        if (!coreService || typeof coreService.triggerDataEvent !== 'function') {
            return
        }
        if (!textarea || typeof textarea.addEventListener !== 'function') {
            return
        }
        core.__imeFixPatched = true
        if (!G.cores.includes(core)) {
            G.cores.push(core)   // registry for live console poking
        }

        // --- composition window tracking --------------------------------------
        let compositionGen = 0
        let inComposition = false
        let armedUntil = -Infinity
        let lastEndAt = -Infinity   // for DEBUG deltas only

        // Transaction-scoped dedup state, reset per composition (compositionstart).
        // sentTexts: payload -> timestamp of its first send this composition.
        // candidateTexts: payloads eligible to be dropped on a repeat — seeded
        // from compositionend.data and from the first real text-commit send.
        let sentTexts = new Map<string, number>()
        let candidateTexts = new Set<string>()

        const resetTransaction = () => {
            sentTexts = new Map()
            candidateTexts = new Set()
        }

        textarea.addEventListener('compositionstart', () => {
            compositionGen++
            inComposition = true
            resetTransaction()      // dedup independently per composition
        })

        textarea.addEventListener('compositionend', (ev: CompositionEvent) => {
            inComposition = false
            lastEndAt = perfNow()
            armedUntil = lastEndAt + G.armMs

            // Seed a candidate from the committed string. Only a hint: it is
            // unreliable on Chromium, so the first real outgoing payload below
            // is the authoritative candidate.
            if (ev.data) {
                candidateTexts.add(ev.data)
            }

            // watchdog: unwedge stuck flags, but never touch a newer composition
            const genAtEnd = compositionGen
            setTimeout(() => {
                if (compositionGen !== genAtEnd) {
                    return          // a new composition started — leave it alone
                }
                const h = core._compositionHelper
                if (!h) {
                    return
                }
                h._isSendingComposition = false
                if (!inComposition) {
                    h._isComposing = false
                }
            }, G.watchdogMs)
        })

        // A non-229 keydown during composition force-finalizes it (the path that
        // can send synchronously and then again via setTimeout). Arm for it too.
        textarea.addEventListener('keydown', (ev: KeyboardEvent) => {
            const h = core._compositionHelper
            const composing = inComposition || h?._isComposing || h?._isSendingComposition
            const isModifier = ev.key === 'Shift' || ev.key === 'Control'
                || ev.key === 'Alt' || ev.key === 'Meta'
            if (composing && ev.keyCode !== 229 && !isModifier) {
                armedUntil = perfNow() + G.armMs
            }
        }, true)

        // --- IME-scoped duplicate drop ----------------------------------------
        const orig = coreService.triggerDataEvent.bind(coreService)
        coreService.triggerDataEvent = (data: string, wasUserInput?: boolean) => {
            const now = perfNow()
            const inImeWindow = inComposition || now <= armedUntil
            if (wasUserInput && data && inImeWindow) {
                const sentAt = sentTexts.get(data)
                const alreadySent = sentAt !== undefined
                const isCandidate = candidateTexts.has(data) || alreadySent

                // First-send-wins: drop only a repeat of a known candidate that
                // we already sent this composition, within the safety window.
                // Never drop the first send — that would eat the only real one
                // if compositionend.data was seeded ahead of it.
                if (isCandidate && alreadySent && now - (sentAt as number) < G.dedupMs) {
                    if (G.debug) {
                        // eslint-disable-next-line no-console
                        console.debug('[ime-fix] drop duplicate', debugInfo(data, now, sentAt as number, lastEndAt, compositionGen))
                    }
                    return          // xterm.js IME double-send
                }

                // Send and record. Seed this payload as a candidate when it
                // looks like committed text, so the unreliable compositionend.data
                // is not the only thing protecting us (covers empty/wrong .data).
                sentTexts.set(data, now)
                if (looksLikeTextCommit(data)) {
                    candidateTexts.add(data)
                }
                if (G.debug) {
                    // eslint-disable-next-line no-console
                    console.debug('[ime-fix] send', debugInfo(data, now, undefined, lastEndAt, compositionGen))
                }
            }
            return orig(data, wasUserInput)
        }
    }
}

// A real IME commit is printable text (kana, kanji, punctuation, space, emoji,
// full-width symbols). Exclude C0 control chars, DEL, and ESC-prefixed escape
// sequences — i.e. arrows (\x1b[D), Backspace (\x7f), Enter (\r/\n) — so OS
// key-repeat right after a commit is never mistaken for a duplicate commit.
function looksLikeTextCommit (data: string): boolean {
    for (let i = 0; i < data.length; i++) {
        const code = data.charCodeAt(i)
        if (code < 0x20 || code === 0x7f) {
            return false
        }
    }
    return data.length > 0
}

function debugInfo (
    data: string, now: number, sentAt: number | undefined,
    lastEndAt: number, gen: number,
): object {
    const hex = Array.from(data.slice(0, 8))
        .map(c => c.codePointAt(0)!.toString(16))
        .join(' ')
    return {
        data: data.slice(0, 24),
        len: data.length,
        hex,
        dtFromEnd: Math.round(now - lastEndAt),
        dtFromPrevSend: sentAt === undefined ? null : Math.round(now - sentAt),
        gen,
    }
}

function perfNow (): number {
    return typeof performance !== 'undefined' && performance.now
        ? performance.now()
        : new Date().getTime()
}
