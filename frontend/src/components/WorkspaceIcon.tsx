const paths = {
  back: "m10 5-7 7 7 7M4 12h17",
  plan: "M3 4h18v16H3z M11 4v6H3m8 4v6m0-8h6m0 0v-3",
  history: "M8 3h12v15H8z M4 7v14h12 M11 8h6m-6 4h6",
  arrow: "M4 12h15m-6-6 6 6-6 6",
};

export function WorkspaceIcon({ name }: { name: keyof typeof paths }) {
  return <svg aria-hidden="true" width="20" height="20" viewBox="0 0 24 24" fill="none"
    stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round"><path d={paths[name]} /></svg>;
}
