type NewUser = {
  name: string;
  company: string;
  email: string;
  password: string;
};

export async function createUser(user: NewUser) {
  const response = await fetch("/api/users", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(user),
  });

  if (response.status === 201) return { created: true } as const;
  if (response.status === 409) {
    return { field: "email", message: "Email already registered." } as const;
  }
  if (response.status === 422) {
    const { detail } = await response.json();
    const field = detail?.[0]?.loc?.[1];
    switch (field) {
      case "name": return { field: "fullName", message: "Use 1–100 characters." } as const;
      case "company": return { field, message: "Use 1–255 characters." } as const;
      case "email": return { field, message: "Enter a valid work email." } as const;
      case "password": return { field, message: "Check the password requirements." } as const;
    }
  }
  throw new Error("Registration request failed");
}
