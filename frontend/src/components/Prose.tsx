/** Text in which `backticks` mark code. */
export default function Prose({ text }: { text: string }) {
  return <p>{text.split(/`([^`\n]+)`/).map((part, i) => (i % 2 ? <code key={i}>{part}</code> : part))}</p>
}
