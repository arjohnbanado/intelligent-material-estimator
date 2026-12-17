const displayDate = new Intl.DateTimeFormat("en-US", {
  month: "long",
  day: "2-digit",
  year: "numeric",
});

export function DisplayDate({
  label,
  value,
}: {
  label?: string;
  value: string;
}) {
  return (
    <span className="display-date">
      {label && <span className="date-label">{label}</span>}
      <time dateTime={value}>{displayDate.format(new Date(value))}</time>
    </span>
  );
}
