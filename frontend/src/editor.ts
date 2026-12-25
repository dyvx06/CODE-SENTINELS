import { loader } from '@monaco-editor/react'
import * as monaco from 'monaco-editor/editor/editor.api.js'
import EditorWorker from 'monaco-editor/editor/editor.worker.js?worker'
import 'monaco-editor/editor/browser/services/contribution.js' // draws the underlines for findings
import 'monaco-editor/features/register.all.js'
import 'monaco-editor/languages/definitions/javascript/register.js'
import 'monaco-editor/languages/definitions/python/register.js'

// Bundled with the app, so the editor works without an internet connection.
self.MonacoEnvironment = { getWorker: () => new EditorWorker() }

monaco.editor.defineTheme('sentinel', {
  base: 'vs',
  inherit: true,
  rules: [
    { token: 'keyword', foreground: '1C4FB8' },
    { token: 'string', foreground: '1A6638' },
    { token: 'number', foreground: '8A4F00' },
    { token: 'comment', foreground: '6A6A64', fontStyle: 'italic' },
  ],
  colors: {
    'editor.background': '#FFFFFF',
    'editor.foreground': '#141414',
    'editorLineNumber.foreground': '#7A7A74',
    'editorLineNumber.activeForeground': '#141414',
    'editor.lineHighlightBackground': '#F4F4F2',
    'editor.lineHighlightBorder': '#00000000',
    ...Object.fromEntries([1, 2, 3, 4, 5, 6].map((n) => [`editorBracketHighlight.foreground${n}`, '#141414'])),
    'editorError.foreground': '#C8102E',
    'editorWarning.foreground': '#8A4F00',
    'editorInfo.foreground': '#1C4FB8',
    'diffEditor.insertedLineBackground': '#1A663818',
    'diffEditor.insertedTextBackground': '#1A663833',
    'diffEditor.removedLineBackground': '#C8102E12',
    'diffEditor.removedTextBackground': '#C8102E30',
  },
})
loader.config({ monaco })

export { monaco }
export const editorOptions = {
  minimap: { enabled: false },
  fontSize: 13,
  scrollBeyondLastLine: false,
  automaticLayout: true,
  fixedOverflowWidgets: true,
} as const
