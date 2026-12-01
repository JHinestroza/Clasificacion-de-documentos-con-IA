import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, it, vi } from "vitest";
import { AuthProvider, useAuth } from "./auth";
import { SourcesModal } from "./pages/Sources";
import { IntakePage } from "./pages/Intake";
import { IdentityApi, errorMessage } from "./api/client";
import type { User } from "./api/models";
import type { SeriesRevision } from "./api/archival";
import type {
    DirectoryPage,
    Source,
    ScopeDetail,
    SourcePreview,
} from "./api/sources";

const admin: User = {
    id: "admin-a",
    username: "synthetic_admin",
    is_active: true,
    is_superuser: true,
    permissions: [],
    created_at: "2026-12-01T10:00:00Z",
};
const fonds = {
    id: "fonds-a",
    name: "Fondo sintético",
    storage_key: "SYNTHETIC",
    active: true,
    incoming_path: null,
};
const initialSource: Source = {
    id: "source-a",
    label: "Origen sintético",
    binding_ref: "synthetic-binding",
    binding_revision: 1,
    revision: 1,
    active: true,
};
const initialScope: ScopeDetail = {
    id: "scope-a",
    source_id: "source-a",
    fonds_id: fonds.id,
    label: "Ámbito sintético",
    revision: 1,
    active: true,
    code_convention: "not_checked",
    prefix_components: ["Caja 001", " carpeta"],
};
const initialPreview: SourcePreview = {
    id: "preview-a",
    scope_id: "scope-a",
    source_id: "source-a",
    fonds_id: fonds.id,
    path_components: [],
    series_id: null,
    state: "paused",
    scan_finished: false,
    coverage: "partial",
    pdf_named_entries: 2,
    regular_pdf_candidates: 1,
    known_size_bytes: 42,
    unknown_size_count: 1,
    excluded_entries: 1,
    access_error_count: 0,
    potential_duplicate_codes: null,
    code_check: "not_checked",
    content_hashes_checked: false,
    pdf_structure_checked: false,
    stop_reason: "step_limit",
    next_cursor: "step-one",
    created_at: "2026-12-01T10:00:00Z",
    expires_at: "2026-12-02T10:00:00Z",
};
const malicious = "<img src=x onerror=alert(1)>";
let current: User;
let sources: Source[];
let scope: ScopeDetail;
let preview: SourcePreview;
let conflict: boolean;
let continueErrors: number;
let observationPages: boolean;
let seriesRows: SeriesRevision[];
let directory: (body: {
    path_components: string[];
    cursor: string | null;
    limit: number;
}) => DirectoryPage;
let fetcher: ReturnType<typeof vi.fn>;
const response = (value: unknown, status = 200) =>
    new Response(JSON.stringify(value), {
        status,
        headers: { "Content-Type": "application/json" },
    });
const body = (options: RequestInit) => JSON.parse(String(options.body));
function SessionReady() {
    const { user } = useAuth();
    return <span>{user?.username ?? "checking"}</span>;
}
function mount() {
    return render(
        <AuthProvider>
            <SessionReady />
            <SourcesModal fonds={fonds} close={() => {}} />
        </AuthProvider>,
    );
}
async function openScope() {
    mount();
    await userEvent.click(
        await screen.findByRole("button", { name: "Abrir Ámbito sintético" }),
    );
    await screen.findByText("No se observaron subcarpetas en esta carpeta.");
}
async function startPreview() {
    await openScope();
    await userEvent.click(
        screen.getByRole("button", {
            name: "Preexplorar carpeta seleccionada",
        }),
    );
    await screen.findByRole("region", { name: "Resultado de preexploración" });
}
const sourceCalls = () =>
    fetcher.mock.calls.filter(([url]) => String(url).includes("/ingestion/"));
const callsEnding = (suffix: string) =>
    fetcher.mock.calls.filter(([url]) => String(url).endsWith(suffix));

beforeEach(() => {
    current = { ...admin };
    sources = [{ ...initialSource }];
    scope = {
        ...initialScope,
        prefix_components: [...initialScope.prefix_components],
    };
    preview = { ...initialPreview };
    conflict = false;
    continueErrors = 0;
    observationPages = false;
    seriesRows = [];
    directory = (data) => ({
        scope_id: scope.id,
        path_components: data.path_components,
        directories: [],
        next_cursor: null,
        enumeration_complete: true,
        partial: false,
        reason: null,
    });
    fetcher = vi.fn(async (input: string, options: RequestInit = {}) => {
        if (input.endsWith("/auth/me")) return response(current);
        if (input.endsWith("/auth/csrf"))
            return response({ csrf_token: "c".repeat(64) });
        if (input.endsWith("/ingestion/fonds")) return response([fonds]);
        if (input.includes("/fonds/fonds-a/batches?")) return response([]);
        if (input.endsWith("/source-bindings"))
            return response([
                { binding_ref: "synthetic-binding", revision: 1 },
            ]);
        if (input.includes("/sources?")) return response(sources);
        if (input.includes("/fonds/fonds-a/source-scopes?")) {
            const { prefix_components: omitted, ...safe } = scope;
            void omitted;
            return response([safe]);
        }
        if (input.endsWith("/sources") && options.method === "POST") {
            const data = body(options);
            const row = { ...initialSource, id: "source-new", ...data };
            sources = [row, ...sources];
            return response(row, 201);
        }
        if (input.endsWith("/sources/source-a/revisions")) {
            if (conflict)
                return response(
                    { detail: "private SQL conflict C:\\private\\root" },
                    409,
                );
            const data = body(options);
            sources = [{ ...initialSource, ...data, revision: 2 }];
            return response(sources[0]);
        }
        if (
            input.endsWith("/source-scopes/scope-a") &&
            options.method === "GET"
        )
            return response(scope);
        if (
            input.endsWith("/fonds/fonds-a/source-scopes") &&
            options.method === "POST"
        ) {
            scope = { ...scope, ...body(options) };
            return response(scope, 201);
        }
        if (input.endsWith("/source-scopes/scope-a/revisions")) {
            if (conflict)
                return response({ detail: "private SQL conflict" }, 409);
            scope = {
                ...scope,
                ...body(options),
                revision: scope.revision + 1,
            };
            return response(scope);
        }
        if (input.endsWith("/source-scopes/scope-a/directories/list"))
            return response(directory(body(options)));
        if (input.endsWith("/source-previews") && options.method === "POST") {
            preview = { ...preview, ...body(options) };
            return response(preview, 201);
        }
        if (
            input.endsWith("/source-previews/preview-a") &&
            options.method === "GET"
        )
            return response(preview);
        if (input.endsWith("/source-previews/preview-a/continue")) {
            if (continueErrors-- > 0)
                return response({ detail: "private cursor conflict" }, 409);
            preview = {
                ...preview,
                state: "finished",
                scan_finished: true,
                next_cursor: null,
                stop_reason: null,
            };
            return response(preview);
        }
        if (input.endsWith("/source-previews/preview-a/cancel")) {
            preview = {
                ...preview,
                state: "cancelled",
                scan_finished: false,
                next_cursor: null,
                stop_reason: "cancelled",
            };
            return response(preview);
        }
        if (
            input.endsWith("/source-previews/preview-a/entries/list") &&
            observationPages &&
            body(options).cursor
        )
            return response({
                entries: [
                    {
                        name: "Second.pdf",
                        path_components: ["Second.pdf"],
                        kind: "pdf",
                        size_bytes: 42,
                        mtime_ns: null,
                        reason: null,
                        code_candidate: null,
                        potential_duplicate: null,
                    },
                ],
                next_cursor: null,
            });
        if (input.endsWith("/source-previews/preview-a/entries/list"))
            return response({
                entries: [
                    {
                        name: malicious,
                        path_components: [malicious],
                        kind: "pdf",
                        size_bytes: null,
                        mtime_ns: Number("1796122800123456700"),
                        reason: null,
                        code_candidate: null,
                        potential_duplicate: null,
                    },
                ],
                next_cursor: observationPages ? "observations-two" : null,
            });
        if (input.includes("/fonds/fonds-a/series?"))
            return response(seriesRows);
        throw new Error("Unexpected synthetic route " + input);
    });
    vi.stubGlobal("fetch", fetcher);
});

it("does not mount any source controls or request source data for ordinary users with reserved permission strings", async () => {
    current = {
        ...admin,
        is_superuser: false,
        permissions: [
            "sources.manage",
            "sources.browse",
            "source_previews.create",
            "source_previews.read",
        ],
    };
    mount();
    await screen.findByText(admin.username);
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(sourceCalls()).toHaveLength(0);
});

it("navigates virtual roots incrementally through an empty page with a cursor and preserves relative components", async () => {
    directory = (data) => ({
        scope_id: scope.id,
        path_components: data.path_components,
        directories: data.path_components.length
            ? [
                  {
                      name: malicious,
                      path_components: [...data.path_components, malicious],
                  },
              ]
            : data.cursor
              ? [{ name: " 001", path_components: [" 001"] }]
              : [],
        next_cursor:
            !data.path_components.length && !data.cursor
                ? "folder-page-two"
                : null,
        enumeration_complete: !!data.path_components.length || !!data.cursor,
        partial: !data.path_components.length && !data.cursor,
        reason: "page_limit",
    });
    const { container } = mount();
    await userEvent.click(
        await screen.findByRole("button", { name: "Abrir Ámbito sintético" }),
    );
    await screen.findByText(
        "Esta página no contiene carpetas; quedan entradas por revisar.",
    );
    expect(
        screen.queryByText("No se observaron subcarpetas en esta carpeta."),
    ).not.toBeInTheDocument();
    expect(
        screen.getByRole("button", { name: "Carpeta superior" }),
    ).toBeDisabled();
    await userEvent.click(
        screen.getByRole("button", { name: "Continuar listado de carpetas" }),
    );
    await userEvent.click(await screen.findByRole("button", { name: "001" }));
    expect(
        await screen.findByRole("button", { name: malicious }),
    ).toBeInTheDocument();
    expect(container.querySelector("img")).toBeNull();
    const listed = callsEnding("/directories/list");
    expect(body(listed[1][1])).toEqual({
        path_components: [],
        cursor: "folder-page-two",
        limit: 20,
    });
    expect(body(listed[2][1])).toEqual({
        path_components: [" 001"],
        cursor: null,
        limit: 20,
    });
    expect(
        listed.every(
            ([url]) =>
                !String(url).includes("001") &&
                !String(url).includes("path_components"),
        ),
    ).toBe(true);
    await userEvent.click(
        screen.getByRole("button", { name: "Carpeta superior" }),
    );
    await waitFor(() =>
        expect(callsEnding("/directories/list")).toHaveLength(4),
    );
    expect(
        body(callsEnding("/directories/list")[3][1]).path_components,
    ).toEqual([]);
});

it("shows observed partial coverage and unchecked codes, continues only with the returned cursor and never imports", async () => {
    await startPreview();
    const result = screen.getByRole("region", {
        name: "Resultado de preexploración",
    });
    expect(within(result).getByText(/Cobertura parcial/)).toBeInTheDocument();
    const codes = within(result).getByText(
        "Posibles códigos duplicados",
    ).parentElement!;
    expect(within(codes).getByText("No comprobado")).toBeInTheDocument();
    expect(await within(result).findAllByText(malicious)).toHaveLength(2);
    expect(within(result).queryByRole("img")).not.toBeInTheDocument();
    expect(
        within(result).getByText(/No se comprobaron hashes ni la estructura/),
    ).toBeInTheDocument();
    expect(callsEnding("/continue")).toHaveLength(0);
    await userEvent.click(
        within(result).getByRole("button", { name: "Continuar tramo" }),
    );
    await within(result).findByRole("heading", {
        name: "Preexploración: Finalizada",
    });
    expect(body(callsEnding("/continue")[0][1])).toEqual({
        cursor: "step-one",
    });
    expect(
        within(result).getByRole("button", { name: "Continuar tramo" }),
    ).toBeDisabled();
    expect(
        sourceCalls().some(([url]) =>
            /batches|import|processing/.test(String(url)),
        ),
    ).toBe(false);
});

it("cancels explicitly and keeps readable observations without offering import", async () => {
    await startPreview();
    await userEvent.click(
        screen.getByRole("button", { name: "Cancelar preexploración" }),
    );
    await screen.findByRole("heading", { name: "Preexploración: Cancelada" });
    expect(body(callsEnding("/cancel")[0][1])).toEqual({});
    expect(
        screen.getByRole("button", { name: "Continuar tramo" }),
    ).toBeDisabled();
    expect(
        screen.getByRole("button", { name: "Preparar nueva preexploración" }),
    ).toBeEnabled();
    expect(await screen.findAllByText(malicious)).toHaveLength(2);
    expect(
        sourceCalls().some(([url]) =>
            /batches|import|processing/.test(String(url)),
        ),
    ).toBe(false);
});

it("shows expired results as non-resumable and can prepare a fresh selection without executing it", async () => {
    preview = {
        ...initialPreview,
        state: "expired",
        next_cursor: null,
        stop_reason: "expired",
    };
    await startPreview();
    expect(
        screen.getByRole("heading", { name: "Preexploración: Caducada" }),
    ).toBeInTheDocument();
    expect(
        screen.getByRole("button", { name: "Continuar tramo" }),
    ).toBeDisabled();
    expect(await screen.findAllByText(malicious)).toHaveLength(2);
    await userEvent.click(
        screen.getByRole("button", { name: "Preparar nueva preexploración" }),
    );
    expect(
        screen.queryByRole("region", { name: "Resultado de preexploración" }),
    ).not.toBeInTheDocument();
    expect(callsEnding("/source-previews")).toHaveLength(1);
    expect(
        screen.getByRole("button", {
            name: "Preexplorar carpeta seleccionada",
        }),
    ).toBeEnabled();
});

it("registers a source only from enabled binding references over the CSRF transport", async () => {
    mount();
    await userEvent.click(
        await screen.findByRole("button", { name: "Administrar" }),
    );
    await userEvent.click(
        await screen.findByRole("button", {
            name: "Registrar origen",
        }),
    );
    await userEvent.type(
        screen.getByLabelText("Nombre del origen"),
        "Nuevo origen",
    );
    const binding = screen.getByLabelText("Ubicación habilitada");
    expect(binding.tagName).toBe("SELECT");
    await userEvent.selectOptions(binding, "synthetic-binding");
    await userEvent.type(
        screen.getByLabelText("Motivo del cambio"),
        "Prueba sintética",
    );
    await userEvent.click(
        screen.getByRole("button", { name: "Guardar origen" }),
    );
    await screen.findByRole("button", { name: "Revisar Nuevo origen" });
    const create = callsEnding("/sources")[0];
    expect(body(create[1])).toEqual({
        label: "Nuevo origen",
        binding_ref: "synthetic-binding",
        reason: "Prueba sintética",
    });
    expect(create[1].credentials).toBe("same-origin");
    expect(new Headers(create[1].headers).get("X-CSRF-Token")).toBe(
        "c".repeat(64),
    );
});

it("preserves a stale source draft and current revision without exposing server details or refreshing it away", async () => {
    conflict = true;
    mount();
    await userEvent.click(
        await screen.findByRole("button", { name: "Administrar" }),
    );
    await userEvent.click(
        await screen.findByRole("button", { name: "Revisar Origen sintético" }),
    );
    await userEvent.clear(screen.getByLabelText("Nombre del origen"));
    await userEvent.type(
        screen.getByLabelText("Nombre del origen"),
        "Borrador conservado",
    );
    await userEvent.click(screen.getByLabelText("Origen activo"));
    await userEvent.type(
        screen.getByLabelText("Motivo del cambio"),
        "Desactivar sintético",
    );
    const loads = fetcher.mock.calls.filter(([url]) =>
        String(url).includes("/sources?"),
    ).length;
    await userEvent.click(
        screen.getByRole("button", { name: "Guardar origen" }),
    );
    await screen.findByText(/Conservamos tu borrador/);
    expect(screen.getByLabelText("Nombre del origen")).toHaveValue(
        "Borrador conservado",
    );
    expect(screen.getByLabelText("Origen activo")).not.toBeChecked();
    expect(
        body(callsEnding("/sources/source-a/revisions")[0][1]),
    ).toMatchObject({
        expected_revision: 1,
        label: "Borrador conservado",
        active: false,
    });
    expect(
        fetcher.mock.calls.filter(([url]) => String(url).includes("/sources?")),
    ).toHaveLength(loads);
    expect(
        screen.queryByText(/private SQL|C:\\private/),
    ).not.toBeInTheDocument();
});

it("loads the exact scope detail before editing, preserves prefix spelling and explicitly confirms code checks", async () => {
    mount();
    await userEvent.click(
        await screen.findByRole("button", { name: "Administrar" }),
    );
    await userEvent.click(
        await screen.findByRole("button", {
            name: "Revisar ámbito Ámbito sintético",
        }),
    );
    const prefix = await screen.findByLabelText("Prefijo relativo");
    expect(prefix).toHaveValue("Caja 001/ carpeta");
    expect(callsEnding("/source-scopes/scope-a")).toHaveLength(1);
    const confirmed = screen.getByLabelText(
        /Confirmo que los nombres de PDF cumplen/,
    );
    expect(confirmed).not.toBeChecked();
    await userEvent.click(confirmed);
    await userEvent.type(
        screen.getByLabelText("Motivo del cambio"),
        "Confirmación sintética",
    );
    await userEvent.click(
        screen.getByRole("button", { name: "Guardar ámbito" }),
    );
    await waitFor(() =>
        expect(callsEnding("/source-scopes/scope-a/revisions")).toHaveLength(1),
    );
    expect(body(callsEnding("/source-scopes/scope-a/revisions")[0][1])).toEqual(
        {
            expected_revision: 1,
            label: "Ámbito sintético",
            prefix_components: ["Caja 001", " carpeta"],
            code_convention: "filename_v1",
            active: true,
            reason: "Confirmación sintética",
        },
    );
    expect(
        fetcher.mock.calls.some(([url]) =>
            String(url).includes("include_inactive=true"),
        ),
    ).toBe(true);
});

it("creates a scope with an unchecked convention and literal relative components by default", async () => {
    mount();
    await userEvent.click(
        await screen.findByRole("button", { name: "Administrar" }),
    );
    await userEvent.click(
        await screen.findByRole("button", {
            name: "Nuevo ámbito en Origen sintético",
        }),
    );
    await userEvent.type(
        screen.getByLabelText("Nombre del ámbito"),
        "Ámbito nuevo",
    );
    await userEvent.type(
        screen.getByLabelText("Prefijo relativo"),
        " 002/Sub carpeta",
    );
    await userEvent.type(
        screen.getByLabelText("Motivo del cambio"),
        "Nueva raíz sintética",
    );
    await userEvent.click(
        screen.getByRole("button", { name: "Guardar ámbito" }),
    );
    await waitFor(() =>
        expect(callsEnding("/fonds/fonds-a/source-scopes")).toHaveLength(1),
    );
    expect(body(callsEnding("/fonds/fonds-a/source-scopes")[0][1])).toEqual({
        source_id: "source-a",
        label: "Ámbito nuevo",
        prefix_components: [" 002", "Sub carpeta"],
        code_convention: "not_checked",
        reason: "Nueva raíz sintética",
    });
});

it("rejects contradictory unchecked duplicate totals without surfacing raw parsing details", async () => {
    preview = { ...initialPreview, potential_duplicate_codes: 0 };
    const api = new IdentityApi(() => {});
    await expect(api.sources.preview("preview-a")).rejects.toThrow();
    try {
        await api.sources.preview("preview-a");
    } catch (error) {
        expect(errorMessage(error)).toBe(
            "No pudimos completar la operación. Inténtalo de nuevo.",
        );
    }
});

it("retries a failed continuation with the same cursor and preserves the visible result until success", async () => {
    await startPreview();
    continueErrors = 1;
    await userEvent.click(
        screen.getByRole("button", { name: "Continuar tramo" }),
    );
    await screen.findByRole("alert");
    expect(
        screen.getByRole("heading", { name: "Preexploración: En pausa" }),
    ).toBeInTheDocument();
    expect(
        screen.getByRole("button", { name: "Continuar tramo" }),
    ).toBeEnabled();
    await userEvent.click(
        screen.getByRole("button", { name: "Continuar tramo" }),
    );
    await screen.findByRole("heading", { name: "Preexploración: Finalizada" });
    expect(
        callsEnding("/continue").map(([, options]) => body(options)),
    ).toEqual([{ cursor: "step-one" }, { cursor: "step-one" }]);
});

it("paginates observations with opaque body cursors", async () => {
    observationPages = true;
    await startPreview();
    await screen.findAllByText(malicious);
    await userEvent.click(
        screen.getByRole("button", { name: "Observaciones siguientes" }),
    );
    await screen.findAllByText("Second.pdf");
    const listed = callsEnding("/entries/list");
    expect(body(listed[1][1])).toEqual({
        cursor: "observations-two",
        limit: 20,
    });
    await userEvent.click(
        screen.getByRole("button", { name: "Observaciones anteriores" }),
    );
    await screen.findAllByText(malicious);
    expect(body(callsEnding("/entries/list")[2][1])).toEqual({
        cursor: null,
        limit: 20,
    });
});

it("requires an explicit same-fonds series choice and distinguishes homonyms by identity", async () => {
    seriesRows = ["series-a", "series-b"].map((id) => ({
        id,
        fonds_id: fonds.id,
        revision: 1,
        name: "Serie homónima",
        active: true,
        actor_id: admin.id,
        created_at: "2026-12-01T10:00:00Z",
        reason: "Creación sintética",
    }));
    seriesRows.push({
        ...seriesRows[0],
        id: "foreign-series",
        fonds_id: "another-fonds",
    });
    await openScope();
    expect(
        fetcher.mock.calls.some(([url]) => String(url).includes("/series?")),
    ).toBe(false);
    await userEvent.click(screen.getByRole("button", { name: "Elegir serie" }));
    const select = await screen.findByLabelText("Serie opcional");
    expect(
        within(select).getByRole("option", {
            name: "Serie homónima · series-a",
        }),
    ).toBeInTheDocument();
    expect(
        within(select).queryByRole("option", { name: /foreign-series/ }),
    ).not.toBeInTheDocument();
    expect(select).toHaveValue("");
    await userEvent.selectOptions(select, "series-b");
    await userEvent.click(
        screen.getByRole("button", {
            name: "Preexplorar carpeta seleccionada",
        }),
    );
    await screen.findByRole("region", { name: "Resultado de preexploración" });
    expect(body(callsEnding("/source-previews")[0][1])).toEqual({
        scope_id: "scope-a",
        path_components: [],
        series_id: "series-b",
    });
});

it("loads source capabilities only after the superuser explicitly opens them from intake", async () => {
    render(
        <AuthProvider>
            <IntakePage />
        </AuthProvider>,
    );
    const launch = await screen.findByRole("button", {
        name: "Orígenes y preexploración",
    });
    expect(
        fetcher.mock.calls.some(([url]) =>
            /source-bindings|source-scopes|source-previews|\/sources/.test(
                String(url),
            ),
        ),
    ).toBe(false);
    await userEvent.click(launch);
    await screen.findByRole("button", { name: "Abrir Ámbito sintético" });
    expect(
        fetcher.mock.calls.some(([url]) =>
            String(url).includes("/source-scopes?"),
        ),
    ).toBe(true);
});
