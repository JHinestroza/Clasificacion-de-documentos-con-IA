import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, it, vi } from "vitest";
import { AuthProvider } from "./auth";
import { SeriesCatalog } from "./pages/SeriesCatalog";
import { DocumentContext } from "./pages/DocumentContext";
import { IdentityApi } from "./api/client";
import type {
    DocumentContext as Context,
    SeriesRevision,
} from "./api/archival";
import type { User } from "./api/models";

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
const initialSeries: SeriesRevision = {
    id: "series-a",
    fonds_id: fonds.id,
    revision: 1,
    name: "Serie sintética",
    active: true,
    actor_id: admin.id,
    created_at: "2026-12-01T10:00:00Z",
    reason: "Creación de prueba",
};
const emptyContext: Context = {
    document_id: "doc-a",
    fonds_id: fonds.id,
    revision: 0,
    series_id: null,
    series_revision: null,
    series_name: null,
    series_current_name: null,
    series_active: null,
    box_number: null,
    folder_number: null,
    folder_name: null,
    document_number: null,
    actor_id: null,
    created_at: null,
    reason: null,
};
let current: User;
let series: SeriesRevision[];
let seriesHistory: SeriesRevision[];
let context: Context;
let contextHistory: Context[];
let conflict: boolean;
let fetcher: ReturnType<typeof vi.fn>;
const response = (value: unknown, status = 200) =>
    new Response(JSON.stringify(value), {
        status,
        headers: { "Content-Type": "application/json" },
    });
function mountCatalog() {
    return render(
        <AuthProvider>
            <SeriesCatalog fonds={fonds} close={() => {}} />
        </AuthProvider>,
    );
}
function mountContext() {
    return render(
        <AuthProvider>
            <DocumentContext id="doc-a" />
        </AuthProvider>,
    );
}

beforeEach(() => {
    current = { ...admin };
    series = [{ ...initialSeries }];
    seriesHistory = [{ ...initialSeries }];
    context = { ...emptyContext };
    contextHistory = [];
    conflict = false;
    fetcher = vi.fn(async (input: string, options: RequestInit = {}) => {
        if (input.endsWith("/auth/me")) return response(current);
        if (input.endsWith("/auth/csrf"))
            return response({ csrf_token: "c".repeat(64) });
        if (input.includes("/fonds/fonds-a/series?")) {
            const offset = Number(
                new URL(input, "https://localhost").searchParams.get("offset"),
            );
            return response(series.slice(offset, offset + 20));
        }
        if (
            input.endsWith("/fonds/fonds-a/series") &&
            options.method === "POST"
        ) {
            const body = JSON.parse(String(options.body));
            const row = {
                ...initialSeries,
                id: "series-new",
                name: body.name,
                reason: body.reason,
            };
            series = [row, ...series];
            return response(row, 201);
        }
        if (
            input.includes("/series/") &&
            input.endsWith("/revisions") &&
            options.method === "POST"
        ) {
            if (conflict)
                return response({ detail: "private SQL conflict" }, 409);
            const body = JSON.parse(String(options.body));
            const id = decodeURIComponent(
                input.split("/series/")[1].split("/")[0],
            );
            const row = {
                ...(series.find((item) => item.id === id) ?? initialSeries),
                revision: body.expected_revision + 1,
                name: body.name,
                active: body.active,
                reason: body.reason,
            };
            series = [row];
            seriesHistory = [row, initialSeries];
            return response(row);
        }
        if (input.includes("/series/series-a/revisions?"))
            return response(seriesHistory);
        if (input.endsWith("/documents/doc-a/context")) {
            if (options.method === "PUT") {
                if (conflict)
                    return response({ detail: "private SQL conflict" }, 409);
                const body = JSON.parse(String(options.body));
                const chosen = series.find((row) => row.id === body.series_id);
                context = {
                    ...context,
                    revision: body.expected_revision + 1,
                    series_id: body.series_id,
                    series_revision: chosen?.revision ?? null,
                    series_name: chosen?.name ?? null,
                    series_current_name: chosen?.name ?? null,
                    series_active: chosen?.active ?? null,
                    box_number: body.box_number,
                    folder_number: body.folder_number,
                    folder_name: body.folder_name,
                    document_number: body.document_number,
                    reason: body.reason,
                    actor_id: admin.id,
                    created_at: "2026-12-01T11:00:00Z",
                };
                contextHistory = [context, ...contextHistory];
            }
            return response(context);
        }
        if (input.includes("/documents/doc-a/context/revisions?"))
            return response(contextHistory);
        return response({}, 404);
    });
    vi.stubGlobal("fetch", fetcher);
});

it("creates a series with a reason and the existing CSRF transport", async () => {
    mountCatalog();
    await userEvent.click(
        await screen.findByRole("button", { name: "Nueva serie" }),
    );
    await userEvent.type(
        screen.getByLabelText("Nombre de la serie"),
        "Correspondencia sintética",
    );
    await userEvent.type(
        screen.getByLabelText("Motivo de esta versión"),
        "Catálogo de prueba",
    );
    await userEvent.click(screen.getByRole("button", { name: "Crear serie" }));
    expect(
        await screen.findByText("Correspondencia sintética"),
    ).toBeInTheDocument();
    const call = fetcher.mock.calls.find(
        ([url, options]) =>
            url.endsWith("/fonds/fonds-a/series") && options.method === "POST",
    );
    expect(JSON.parse(String(call?.[1].body))).toEqual({
        name: "Correspondencia sintética",
        reason: "Catálogo de prueba",
    });
    expect(call?.[1].headers).toMatchObject({ "X-CSRF-Token": "c".repeat(64) });
});

it("renames and deactivates a series through a new revision and preserves visible history", async () => {
    mountCatalog();
    await userEvent.click(
        await screen.findByRole("button", {
            name: "Editar serie Serie sintética · Ref. series-a",
        }),
    );
    await userEvent.clear(screen.getByLabelText("Nombre de la serie"));
    await userEvent.type(
        screen.getByLabelText("Nombre de la serie"),
        "Serie corregida",
    );
    await userEvent.click(screen.getByLabelText("Serie activa"));
    await userEvent.type(
        screen.getByLabelText("Motivo de esta versión"),
        "Corrección de catálogo",
    );
    await userEvent.click(
        screen.getByRole("button", { name: "Guardar versión de serie" }),
    );
    await userEvent.click(
        await screen.findByRole("button", {
            name: "Historial de Serie corregida · Ref. series-a",
        }),
    );
    expect(
        await screen.findByText("Versión 1 · Serie sintética"),
    ).toBeInTheDocument();
    expect(screen.getByText("Versión 2 · Serie corregida")).toBeInTheDocument();
    const call = fetcher.mock.calls.find(
        ([url, options]) =>
            url.endsWith("/series/series-a/revisions") &&
            options.method === "POST",
    );
    expect(JSON.parse(String(call?.[1].body))).toEqual({
        expected_revision: 1,
        name: "Serie corregida",
        active: false,
        reason: "Corrección de catálogo",
    });
});

it("keeps the catalogue read only for ordinary users even with reserved permission strings", async () => {
    current = {
        ...admin,
        is_superuser: false,
        permissions: [
            "documents.read",
            "series.manage",
            "documents.context.update",
        ],
    };
    mountCatalog();
    expect(await screen.findByText("Serie sintética")).toBeInTheDocument();
    expect(
        screen.queryByRole("button", { name: "Nueva serie" }),
    ).not.toBeInTheDocument();
    expect(
        screen.queryByRole("button", { name: /Editar serie/ }),
    ).not.toBeInTheDocument();
    await userEvent.click(
        screen.getByRole("button", {
            name: "Historial de Serie sintética · Ref. series-a",
        }),
    );
    expect(
        await screen.findByText("Versión 1 · Serie sintética"),
    ).toBeInTheDocument();
});

it("does not request the new context until the operator opens it", async () => {
    mountContext();
    await waitFor(() =>
        expect(
            fetcher.mock.calls.some(([url]) => url.endsWith("/auth/me")),
        ).toBe(true),
    );
    expect(fetcher.mock.calls.some(([url]) => url.includes("/context"))).toBe(
        false,
    );
    await userEvent.click(
        screen.getByRole("button", { name: "Consultar contexto" }),
    );
    expect(
        await screen.findByText("Sin contexto administrativo registrado."),
    ).toBeInTheDocument();
});

it("preserves zeros, sends a complete nullable snapshot and displays the correction history", async () => {
    mountContext();
    await userEvent.click(
        screen.getByRole("button", { name: "Consultar contexto" }),
    );
    await userEvent.click(
        await screen.findByRole("button", { name: "Corregir contexto" }),
    );
    await userEvent.selectOptions(
        await screen.findByLabelText("Serie del documento"),
        "series-a",
    );
    await userEvent.type(screen.getByLabelText("Caja"), "003");
    await userEvent.type(screen.getByLabelText("No. Carpeta"), "001");
    await userEvent.type(
        screen.getByLabelText("Motivo de la corrección"),
        "Asignación sintética",
    );
    await userEvent.click(
        screen.getByRole("button", { name: "Guardar contexto" }),
    );
    expect(
        await screen.findByText("La corrección administrativa quedó guardada."),
    ).toBeInTheDocument();
    expect(screen.getByText("003")).toBeInTheDocument();
    const call = fetcher.mock.calls.find(
        ([url, options]) =>
            url.endsWith("/documents/doc-a/context") &&
            options.method === "PUT",
    );
    expect(JSON.parse(String(call?.[1].body))).toEqual({
        expected_revision: 0,
        series_id: "series-a",
        box_number: "003",
        folder_number: "001",
        folder_name: null,
        document_number: null,
        reason: "Asignación sintética",
    });
    await userEvent.click(
        screen.getByRole("button", { name: "Ver historial del contexto" }),
    );
    const history = await screen.findByRole("region", {
        name: "Historial del contexto",
    });
    expect(await within(history).findByText("003")).toBeInTheDocument();
    expect(
        within(history).getByText(/Asignación sintética/),
    ).toBeInTheDocument();
});

it("shows an ordinary reader administrative values without correction or metadata requests", async () => {
    current = {
        ...admin,
        is_superuser: false,
        permissions: ["documents.read", "documents.context.update"],
    };
    context = {
        ...emptyContext,
        revision: 1,
        box_number: "009",
        reason: "Dato sintético",
    };
    mountContext();
    await userEvent.click(
        screen.getByRole("button", { name: "Consultar contexto" }),
    );
    expect(await screen.findByText("009")).toBeInTheDocument();
    expect(
        screen.queryByRole("button", { name: "Corregir contexto" }),
    ).not.toBeInTheDocument();
    expect(fetcher.mock.calls.some(([url]) => url.includes("/results/"))).toBe(
        false,
    );
});

it("retains a conflicting correction as a draft and never exposes server diagnostics", async () => {
    conflict = true;
    mountContext();
    await userEvent.click(
        screen.getByRole("button", { name: "Consultar contexto" }),
    );
    await userEvent.click(
        await screen.findByRole("button", { name: "Corregir contexto" }),
    );
    await userEvent.type(screen.getByLabelText("Caja"), "004");
    await userEvent.type(
        screen.getByLabelText("Motivo de la corrección"),
        "Borrador concurrente",
    );
    await userEvent.click(
        screen.getByRole("button", { name: "Guardar contexto" }),
    );
    expect(await screen.findByRole("alert")).toHaveTextContent(
        "entra en conflicto",
    );
    expect(screen.getByLabelText("Caja")).toHaveValue("004");
    expect(screen.queryByText(/private SQL/)).not.toBeInTheDocument();
    expect(
        screen.queryByText("La corrección administrativa quedó guardada."),
    ).not.toBeInTheDocument();
});

it("loads additional series choices beyond the first page and permits clearing an inactive assignment", async () => {
    series = Array.from({ length: 21 }, (_, index) => ({
        ...initialSeries,
        id: "series-" + index,
        name: "Serie " + index,
        active: index !== 0,
    }));
    context = {
        ...emptyContext,
        revision: 2,
        series_id: "series-0",
        series_revision: 1,
        series_name: "Serie 0",
        series_current_name: "Serie 0",
        series_active: false,
    };
    mountContext();
    await userEvent.click(
        screen.getByRole("button", { name: "Consultar contexto" }),
    );
    await userEvent.click(
        await screen.findByRole("button", { name: "Corregir contexto" }),
    );
    await userEvent.click(
        await screen.findByRole("button", { name: "Cargar más series" }),
    );
    expect(
        await screen.findByRole("option", {
            name: "Serie 20 · Ref. series-20",
        }),
    ).toBeInTheDocument();
    await userEvent.selectOptions(
        screen.getByLabelText("Serie del documento"),
        "",
    );
    await userEvent.type(
        screen.getByLabelText("Motivo de la corrección"),
        "Retirar asociación anterior",
    );
    await userEvent.click(
        screen.getByRole("button", { name: "Guardar contexto" }),
    );
    expect(
        await screen.findByText("La corrección administrativa quedó guardada."),
    ).toBeInTheDocument();
    const call = fetcher.mock.calls.find(
        ([url, options]) =>
            url.endsWith("/documents/doc-a/context") &&
            options.method === "PUT",
    );
    expect(JSON.parse(String(call?.[1].body))).toMatchObject({
        expected_revision: 2,
        series_id: null,
    });
});

it("rejects malformed administrative responses rather than coercing values", async () => {
    vi.stubGlobal(
        "fetch",
        vi.fn().mockResolvedValue(response({ ...emptyContext, revision: "0" })),
    );
    await expect(new IdentityApi().archival.context("doc-a")).rejects.toThrow(
        "Invalid administrative response",
    );
});

it("distinguishes same-named catalogue entries by their complete stable reference", async () => {
    const first = "22222222-2222-4222-8222-222222222221";
    const second = "22222222-2222-4222-8222-222222222222";
    series = [
        { ...initialSeries, id: first },
        { ...initialSeries, id: second },
    ];
    mountCatalog();
    expect(await screen.findByText("Ref. " + first)).toBeInTheDocument();
    expect(screen.getByText("Ref. " + second)).toBeInTheDocument();
    await userEvent.click(
        screen.getByRole("button", {
            name: "Editar serie Serie sintética · Ref. " + second,
        }),
    );
    await userEvent.clear(screen.getByLabelText("Nombre de la serie"));
    await userEvent.type(
        screen.getByLabelText("Nombre de la serie"),
        "Nombre corregido",
    );
    await userEvent.type(
        screen.getByLabelText("Motivo de esta versión"),
        "Distinguir la segunda serie",
    );
    await userEvent.click(
        screen.getByRole("button", { name: "Guardar versión de serie" }),
    );
    expect(
        await screen.findByText("La versión de la serie quedó guardada."),
    ).toBeInTheDocument();
    expect(
        fetcher.mock.calls.some(
            ([url, options]) =>
                url.endsWith("/series/" + second + "/revisions") &&
                options.method === "POST",
        ),
    ).toBe(true);
});

it("selects the correct UUID among homonymous series without altering documentary identity", async () => {
    const first = "22222222-2222-4222-8222-222222222221";
    const second = "22222222-2222-4222-8222-222222222222";
    series = [
        { ...initialSeries, id: first },
        { ...initialSeries, id: second },
    ];
    mountContext();
    await userEvent.click(
        screen.getByRole("button", { name: "Consultar contexto" }),
    );
    await userEvent.click(
        await screen.findByRole("button", { name: "Corregir contexto" }),
    );
    const selected = await screen.findByRole("option", {
        name: "Serie sintética · Ref. " + second,
    });
    expect(
        screen.getByRole("option", { name: "Serie sintética · Ref. " + first }),
    ).toBeInTheDocument();
    await userEvent.selectOptions(
        screen.getByLabelText("Serie del documento"),
        selected,
    );
    expect(
        screen.getByText("Referencia seleccionada: " + second),
    ).toBeInTheDocument();
    expect(screen.getByLabelText("No. Documento")).toHaveAccessibleDescription(
        "Este dato administrativo adicional no modifica el código archivístico. Déjalo vacío si el inventario no lo confirma.",
    );
    await userEvent.type(
        screen.getByLabelText("Motivo de la corrección"),
        "Elegir la segunda serie homónima",
    );
    await userEvent.click(
        screen.getByRole("button", { name: "Guardar contexto" }),
    );
    expect(
        await screen.findByText("La corrección administrativa quedó guardada."),
    ).toBeInTheDocument();
    const call = fetcher.mock.calls.find(
        ([url, options]) =>
            url.endsWith("/documents/doc-a/context") &&
            options.method === "PUT",
    );
    const body = JSON.parse(String(call?.[1].body));
    expect(body.series_id).toBe(second);
    expect(body).not.toHaveProperty("code");
    expect(body.document_number).toBeNull();
});
