export const passwordHint =
  "Use 8–128 characters with uppercase and lowercase letters, a number, and a symbol.";

export function validateNewPassword(password: string): string | true {
  const length = Array.from(password).length;
  if (length < 8 || length > 128) return "Use 8–128 characters.";
  if (!/\p{Lu}/u.test(password)) return "Add an uppercase letter.";
  if (!/\p{Ll}/u.test(password)) return "Add a lowercase letter.";
  if (!/\p{Nd}/u.test(password)) return "Add a number.";
  if (!/[\p{P}\p{S}]/u.test(password)) return "Add a symbol.";
  return true;
}
