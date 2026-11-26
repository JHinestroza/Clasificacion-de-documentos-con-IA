import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, it, vi } from "vitest";
import { AuthProvider } from "./auth";
import { App } from "./App";
import type { User } from "./api/models";
import type { ProfileDefinition } from "./api/processing";

const id = "11111111-1111-4111-8111-111111111111";
const fonds = { id: "fonds-a", name: "UFM", storage_key: "UFM", active: true };
const other = {
    id: "fonds-b",
    name: "Otro fondo",
    storage_key: "OTRO",
    active: true,
};
const admin: User = {
    id,
    username: "synthetic_admin",
    is_active: true,
    is_superuser: true,
    permissions: [],
    created_at: "2026-11-26T10:00:00Z",
};
const definition: ProfileDefinition = {
    name: "Perfil ficticio",
    instructions: "Solo documentos ficticios.",
    fields: [
        {
            key: "titulo",
            label: "Título",
            type: "string",
            required: true,
            max_length: 300,
            max_items: 100,
            choices: [],
        },
    ],
};
const document = {
    id: "doc-a",
    code: "CAB01",
    pages: 2,
    state: "succeeded",
    job_id: "job-a",
    attempt: 1,
    reason: null,
    profile_version: 1,
    created_at: "2026-11-26T10:00:00Z",
};
const failure = {
    id: "failure-a",
    original_name: "CAB02.pdf",
    code: "CAB02",
    stage: "processing",
    reason: "provider_outcome_unknown",
    execution_state: "failed",
    created_at: "2026-11-26T10:00:00Z",
};
let current: User;
let content: boolean;
let failed: (typeof failure)[];
let profiles: unknown[];
let fetcher: ReturnType<typeof vi.fn>;
let deferFirst: ((value: Response) => void) | null;
let delayed: boolean;
let pilot: boolean;
const response = (body: unknown, status = 200) =>
    new Response(JSON.stringify(body), {
        status,
        headers: { "Content-Type": "application/json" },
    });
function mount() {
    window.location.hash = "procesamiento";
    return render(
        <AuthProvider>
            <App />
        </AuthProvider>,
    );
}
beforeEach(() => {
    current = { ...admin };
    content = true;
    failed = [failure];
    profiles = [];
    delayed = false;
    pilot = false;
    deferFirst = null;
    fetcher = vi.fn(async (input: string, options: RequestInit = {}) => {
        if (input.endsWith("/auth/me")) return response(current);
        if (input.endsWith("/auth/csrf"))
            return response({ csrf_token: "c".repeat(64) });
        if (input.endsWith("/processing/overview"))
            return response({
                fonds: [fonds, other],
                model: "gpt-5.4-mini-2026-03-17",
                enabled: false,
                key_configured: false,
                worker_deferred: !pilot,
                payment_approval_required: pilot,
            });
        if (input.endsWith("/processing/template")) return response(definition);
        if (input.endsWith("/profiles") && options.method === "POST") {
            const body = JSON.parse(String(options.body));
            profiles = [
                {
                    id: "profile-a",
                    version: 1,
                    active: true,
                    definition: body.definition,
                    created_at: "2026-11-26T11:00:00Z",
                },
            ];
            return response(profiles[0], 201);
        }
        if (input.endsWith("/profiles")) return response(profiles);
        if (input.includes("/documents?")) {
            if (input.includes("fonds-b"))
                return response([{ ...document, id: "doc-b", code: "OTRO01" }]);
            if (delayed)
                return new Promise<Response>((resolve) => {
                    deferFirst = resolve;
                });
            return response([document]);
        }
        if (input.endsWith("/documents/doc-a"))
            return response({
                id: document.id,
                code: document.code,
                pages: 2,
                can_read_content: content,
                attempts: [
                    {
                        job_id: "job-a",
                        attempt: 1,
                        state: "succeeded",
                        reason: null,
                        model: "gpt-5.4-mini-2026-03-17",
                        profile_version: 1,
                        input_tokens: 10,
                        output_tokens: 8,
                    },
                ],
            });
        if (input.includes("/results/"))
            return response({
                result: {
                    fields: {
                        titulo: {
                            value: "<img src=x onerror=alert(1)>",
                            pages: [1, 2],
                        },
                    },
                    warnings: [],
                },
                labels: { titulo: "Título" },
            });
        if (input.includes("/failures?")) return response(failed);
        if (input.endsWith("/dismiss") || input.endsWith("/retry")) {
            failed = [];
            return response({ state: "dismissed" });
        }
        return response({}, 404);
    });
    vi.stubGlobal("fetch", fetcher);
});

it("explains that a funded key does not authorize pilot consumption", async () => {
    pilot = true;
    mount();
    expect(await screen.findByText("Piloto aislado")).toBeInTheDocument();
    expect(
        screen.getByText(/Añadir una clave con saldo no inicia envíos/),
    ).toBeInTheDocument();
    expect(
        screen.queryByText("Clave configurada en el servidor"),
    ).not.toBeInTheDocument();
});

it("rejects the processing URL without consultation permission", async () => {
    current = { ...admin, is_superuser: false, permissions: [] };
    mount();
    expect(
        await screen.findByRole("heading", { name: "Acceso restringido" }),
    ).toBeInTheDocument();
    expect(
        fetcher.mock.calls.some(([url]) =>
            String(url).includes("/processing/"),
        ),
    ).toBe(false);
});

it("shows completed metadata and evidence as text without executing document HTML", async () => {
    current = {
        ...admin,
        is_superuser: false,
        permissions: ["documents.read", "documents.content.read"],
    };
    mount();
    await userEvent.click(
        await screen.findByRole("button", { name: "Ver documento CAB01" }),
    );
    expect(
        await screen.findByText("<img src=x onerror=alert(1)>"),
    ).toBeInTheDocument();
    expect(screen.getByText("Páginas de origen: 1, 2")).toBeInTheDocument();
    expect(globalThis.document.querySelector("img")).toBeNull();
    expect(
        screen.queryByRole("button", { name: "Perfiles" }),
    ).not.toBeInTheDocument();
});

it("does not request metadata values for a state-only reader", async () => {
    current = {
        ...admin,
        is_superuser: false,
        permissions: ["documents.read"],
    };
    content = false;
    mount();
    await userEvent.click(
        await screen.findByRole("button", { name: "Ver documento CAB01" }),
    );
    expect(
        await screen.findByText(/La lectura de metadatos requiere permiso/),
    ).toBeInTheDocument();
    expect(
        fetcher.mock.calls.some(([url]) => String(url).includes("/results/")),
    ).toBe(false);
});

it("requires a reason, sends CSRF and retires eligibility without a DELETE request", async () => {
    const user = userEvent.setup();
    mount();
    await user.click(await screen.findByRole("button", { name: "Fallidos" }));
    await user.click(await screen.findByRole("button", { name: "Retirar" }));
    const dialog = screen.getByRole("dialog");
    await user.click(
        within(dialog).getByRole("button", { name: "Retirar de reintentos" }),
    );
    expect(
        fetcher.mock.calls.some(([url]) => String(url).endsWith("/dismiss")),
    ).toBe(false);
    await user.type(
        within(dialog).getByLabelText("Motivo de la acción"),
        "Retirada ficticia documentada",
    );
    await user.click(
        within(dialog).getByRole("button", { name: "Retirar de reintentos" }),
    );
    expect(
        await screen.findByText(/Documento retirado de reintentos/),
    ).toBeInTheDocument();
    const call = fetcher.mock.calls.find(([url]) =>
        String(url).endsWith("/dismiss"),
    );
    expect(JSON.parse(String(call?.[1].body))).toEqual({
        reason: "Retirada ficticia documentada",
    });
    expect((call?.[1].headers as Record<string, string>)["X-CSRF-Token"]).toBe(
        "c".repeat(64),
    );
    expect(
        fetcher.mock.calls.some(([, options]) => options.method === "DELETE"),
    ).toBe(false);
});

it("registers an authorized retry with its reason", async () => {
    const user = userEvent.setup();
    mount();
    await user.click(await screen.findByRole("button", { name: "Fallidos" }));
    await user.click(await screen.findByRole("button", { name: "Reprocesar" }));
    const dialog = screen.getByRole("dialog");
    expect(
        within(dialog).getByText(/pudo haberse facturado/),
    ).toBeInTheDocument();
    await user.type(
        within(dialog).getByLabelText("Motivo de la acción"),
        "Configuración corregida",
    );
    await user.click(
        within(dialog).getByRole("button", { name: "Reprocesar documento" }),
    );
    expect(
        await screen.findByText("El reintento quedó registrado."),
    ).toBeInTheDocument();
});

it("creates an editable versioned profile without accepting API credentials in the form", async () => {
    const user = userEvent.setup();
    mount();
    await user.click(await screen.findByRole("button", { name: "Perfiles" }));
    await user.click(
        await screen.findByRole("button", { name: "Crear primer perfil" }),
    );
    const dialog = screen.getByRole("dialog");
    await user.click(
        within(dialog).getByRole("button", { name: "Agregar campo" }),
    );
    expect(within(dialog).getByLabelText("Etiqueta del campo 2")).toHaveValue(
        "Nuevo campo",
    );
    await user.click(
        within(dialog).getByRole("button", { name: "Quitar campo 2" }),
    );
    await user.type(
        within(dialog).getByLabelText("Motivo de esta versión"),
        "Perfil inicial de prueba",
    );
    await user.click(
        within(dialog).getByRole("button", { name: "Guardar nueva versión" }),
    );
    expect(
        await screen.findByText(/Nueva versión guardada y activa/),
    ).toBeInTheDocument();
    const call = fetcher.mock.calls.find(
        ([url, options]) =>
            String(url).endsWith("/profiles") && options.method === "POST",
    );
    const body = JSON.parse(String(call?.[1].body));
    expect(body.definition.fields[0].key).toBe("titulo");
    expect(body.reason).toBe("Perfil inicial de prueba");
    expect(JSON.stringify(body)).not.toContain("api_key");
});

it("discards a late document response after switching fonds", async () => {
    delayed = true;
    mount();
    await waitFor(() => expect(deferFirst).not.toBeNull());
    await userEvent.selectOptions(
        screen.getByLabelText("Fondo documental"),
        "fonds-b",
    );
    expect(await screen.findByText("OTRO01")).toBeInTheDocument();
    const resolve = deferFirst;
    if (!resolve) throw new Error("Missing synthetic pending request");
    resolve(response([document]));
    await waitFor(() =>
        expect(screen.queryByText("CAB01")).not.toBeInTheDocument(),
    );
    expect(screen.getByText("OTRO01")).toBeInTheDocument();
});
