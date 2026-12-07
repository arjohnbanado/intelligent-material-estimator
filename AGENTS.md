# SpecPlan BOM

SpecPlan turns site drawings into bills of materials. The main workflow is to open a project, upload a floor plan with a symbol legend, generate an estimate, and review it alongside the source drawing.

## Application structure

- The frontend uses React, TypeScript, Vite, React Router, and React Hook Form. Keep API calls in `frontend/src/api`, form rules in `frontend/src/validation` where applicable, and shared controls in `frontend/src/components`.
- Use client-side links and router navigation for internal destinations. Login is the guest entry point, registration lives at `/signup`, and successful login opens `/projects`. An authenticated visitor to an account page should land on the project list.
- The FastAPI backend separates HTTP handlers in `backend/routers`, request and response schemas in `backend/schemas`, persistence models in `backend/models`, and workflow logic in `backend/services`. Keep local AI prompts in `backend/prompts`. Preserve cookie-based authentication and scope project and BOM queries to the authenticated user.

## Workspace and presentation

- Keep the projects directory full width. Its header contains the brand, profile, and sign-out action. Expose BOM history only within a project, through its sidebar. Preserve the project context when moving between the floor plan, BOM history, and individual estimates.
- Keep the workspace header and sidebar stationary while the main pane scrolls. Use the light sidebar surface, visible active item, and labeled back link. On narrow screens, keep the same destinations reachable.
- Reuse the warm paper surfaces, ink text, and red title accent from `frontend/src/index.css`. Use Instrument Serif for display headings and DM Sans for controls and body text. Use the dark forest-green primary treatment for main actions and the destructive variant for delete confirmations.
- Reuse shared button sizes, radius, hover, disabled, and keyboard-focus treatments. Keep shadows subtle. Give icon-only controls accessible names. Use concise headings and descriptions that explain what the user can do.
- Project cards lead with the project name, followed by a labeled site address. Keep creation date and the open action in the footer, with edit and delete in the separate actions menu.
- Render visible dates with `DisplayDate` in the viewer’s local time zone, for example **December 07, 2026**. Use a muted label and a stronger weight for the date value. Preserve the original timestamp in the API and the HTML `time` element.

## Forms, drawings, and estimates

- Use React Hook Form for input validation, place feedback by the relevant field or action, and reserve space for errors. Use dialogs for project creation and editing, and the shared confirmation dialog for destructive actions.
- Match loading skeletons to the content they replace. During a pending operation, disable duplicate submissions and show progress. Registration success uses a five-second countdown before returning to login.
- Let the upload panel fill the available space as its minimum size. Taller feedback expands the panel and scrolls with the main pane. Use consistent upload button wording and friendly guidance. Keep the selected image visible when a preview is available. Preserve pan, zoom, and fit controls on the drawing and BOM reference views.
- Validate file type and size before drawing analysis. The local vision workflow checks for a floor plan and symbol legend. Keep BOM columns extensible, explain empty estimates, and retain the source drawing with its generated record.

## Verification

From `frontend`, run `npm run build` and `npm run lint` for frontend changes. For layout changes, check wide and narrow screens and the affected loading, error, and populated states. Backend workflow tests live in `backend/tests`; run the relevant suites from `backend` using the project’s Python environment.
