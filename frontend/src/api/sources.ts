/** Authorized source metadata; this client never imports files or requests AI. */
export type CodeConvention = "not_checked" | "filename_v1";
export interface SourceBinding {
    binding_ref: string;
    revision: number;
}
export interface Source {
    id: string;
    label: string;
    binding_ref: string;
    binding_revision: number;
    revision: number;
    active: boolean;
}
export interface SourceScope {
    id: string;
    source_id: string;
    fonds_id: string;
    label: string;
    revision: number;
    active: boolean;
    code_convention: CodeConvention;
}
export interface ScopeDetail extends SourceScope {
    prefix_components: string[];
}
export interface DirectoryPage {
    scope_id: string;
    path_components: string[];
    directories: { name: string; path_components: string[] }[];
    next_cursor: string | null;
    enumeration_complete: boolean;
    partial: boolean;
    reason: string | null;
}
export type PreviewState =
    | "ready"
    | "scanning"
    | "paused"
    | "finished"
    | "cancelled"
    | "expired"
    | "interrupted";
export interface SourcePreview {
    id: string;
    scope_id: string;
    source_id: string;
    fonds_id: string;
    path_components: string[];
    series_id: string | null;
    state: PreviewState;
    scan_finished: boolean;
    coverage: "partial" | "complete";
    pdf_named_entries: number;
    regular_pdf_candidates: number;
    known_size_bytes: number;
    unknown_size_count: number;
    excluded_entries: number;
    access_error_count: number;
    potential_duplicate_codes: number | null;
    code_check: CodeConvention;
    content_hashes_checked: false;
    pdf_structure_checked: false;
    stop_reason: string | null;
    next_cursor: string | null;
    created_at: string;
    expires_at: string;
}
export interface SourceObservation {
    path_components: string[];
    name: string;
    kind: "directory" | "pdf" | "file" | "excluded" | "error";
    size_bytes: number | null;
    mtime_ns: number | null;
    reason: string | null;
    code_candidate: string | null;
    potential_duplicate: boolean | null;
}
export interface ObservationPage {
    entries: SourceObservation[];
    next_cursor: string | null;
}
export interface ScopeInput {
    label: string;
    prefix_components: string[];
    code_convention: CodeConvention;
    reason: string;
}
type Transport = (
    path: string,
    method?: string,
    body?: unknown,
    signal?: AbortSignal,
) => Promise<unknown>;
function invalid(): never {
    throw new Error("Invalid source response");
}
function object(value: unknown): Record<string, unknown> {
    return value && typeof value === "object" && !Array.isArray(value)
        ? (value as Record<string, unknown>)
        : invalid();
}
function text(value: unknown): string {
    return typeof value === "string" ? value : invalid();
}
function number(value: unknown): number {
    return typeof value === "number" &&
        Number.isSafeInteger(value) &&
        value >= 0
        ? value
        : invalid();
}
function finiteNumber(value: unknown): number {
    return typeof value === "number" && Number.isFinite(value) && value >= 0
        ? value
        : invalid();
}
function bool(value: unknown): boolean {
    return typeof value === "boolean" ? value : invalid();
}
function nullable(value: unknown): string | null {
    return value === null ? null : text(value);
}
function rows(value: unknown): unknown[] {
    return Array.isArray(value) ? value : invalid();
}
function components(value: unknown): string[] {
    return rows(value).map(text);
}
function convention(value: unknown): CodeConvention {
    return value === "not_checked" || value === "filename_v1"
        ? value
        : invalid();
}
function source(value: unknown): Source {
    const r = object(value);
    return {
        id: text(r.id),
        label: text(r.label),
        binding_ref: text(r.binding_ref),
        binding_revision: number(r.binding_revision),
        revision: number(r.revision),
        active: bool(r.active),
    };
}
function scope(value: unknown): SourceScope {
    const r = object(value);
    return {
        id: text(r.id),
        source_id: text(r.source_id),
        fonds_id: text(r.fonds_id),
        label: text(r.label),
        revision: number(r.revision),
        active: bool(r.active),
        code_convention: convention(r.code_convention),
    };
}
function scopeDetail(value: unknown): ScopeDetail {
    return {
        ...scope(value),
        prefix_components: components(object(value).prefix_components),
    };
}
function preview(value: unknown): SourcePreview {
    const r = object(value);
    const state = text(r.state);
    if (
        ![
            "ready",
            "scanning",
            "paused",
            "finished",
            "cancelled",
            "expired",
            "interrupted",
        ].includes(state)
    )
        invalid();
    if (r.coverage !== "partial" && r.coverage !== "complete") invalid();
    if (r.content_hashes_checked !== false || r.pdf_structure_checked !== false)
        invalid();
    const codeCheck = convention(r.code_check);
    const duplicate =
        r.potential_duplicate_codes === null
            ? null
            : number(r.potential_duplicate_codes);
    if (codeCheck === "not_checked" && duplicate !== null) invalid();
    return {
        id: text(r.id),
        scope_id: text(r.scope_id),
        source_id: text(r.source_id),
        fonds_id: text(r.fonds_id),
        path_components: components(r.path_components),
        series_id: nullable(r.series_id),
        state: state as PreviewState,
        scan_finished: bool(r.scan_finished),
        coverage: r.coverage,
        pdf_named_entries: number(r.pdf_named_entries),
        regular_pdf_candidates: number(r.regular_pdf_candidates),
        known_size_bytes: number(r.known_size_bytes),
        unknown_size_count: number(r.unknown_size_count),
        excluded_entries: number(r.excluded_entries),
        access_error_count: number(r.access_error_count),
        potential_duplicate_codes: duplicate,
        code_check: codeCheck,
        content_hashes_checked: false,
        pdf_structure_checked: false,
        stop_reason: nullable(r.stop_reason),
        next_cursor: nullable(r.next_cursor),
        created_at: text(r.created_at),
        expires_at: text(r.expires_at),
    };
}
function observation(value: unknown): SourceObservation {
    const r = object(value),
        kind = text(r.kind);
    if (!["directory", "pdf", "file", "excluded", "error"].includes(kind))
        invalid();
    return {
        path_components: components(r.path_components),
        name: text(r.name),
        kind: kind as SourceObservation["kind"],
        size_bytes: r.size_bytes === null ? null : number(r.size_bytes),
        mtime_ns: r.mtime_ns === null ? null : finiteNumber(r.mtime_ns),
        reason: nullable(r.reason),
        code_candidate: nullable(r.code_candidate),
        potential_duplicate:
            r.potential_duplicate === null ? null : bool(r.potential_duplicate),
    };
}
const prefix = "/ingestion";
export class SourcesApi {
    constructor(private readonly request: Transport) {}
    async bindings(signal?: AbortSignal): Promise<SourceBinding[]> {
        return rows(
            await this.request(
                prefix + "/source-bindings",
                "GET",
                undefined,
                signal,
            ),
        ).map((value) => {
            const r = object(value);
            return {
                binding_ref: text(r.binding_ref),
                revision: number(r.revision),
            };
        });
    }
    async sources(offset = 0, signal?: AbortSignal): Promise<Source[]> {
        return rows(
            await this.request(
                prefix + "/sources?limit=20&offset=" + offset,
                "GET",
                undefined,
                signal,
            ),
        ).map(source);
    }
    async createSource(
        label: string,
        binding_ref: string,
        reason: string,
    ): Promise<Source> {
        return source(
            await this.request(prefix + "/sources", "POST", {
                label,
                binding_ref,
                reason,
            }),
        );
    }
    async reviseSource(
        current: Source,
        label: string,
        binding_ref: string,
        active: boolean,
        reason: string,
    ): Promise<Source> {
        return source(
            await this.request(
                prefix +
                    "/sources/" +
                    encodeURIComponent(current.id) +
                    "/revisions",
                "POST",
                {
                    expected_revision: current.revision,
                    label,
                    binding_ref,
                    active,
                    reason,
                },
            ),
        );
    }
    async scopes(
        fonds: string,
        offset = 0,
        includeInactive = false,
        signal?: AbortSignal,
    ): Promise<SourceScope[]> {
        return rows(
            await this.request(
                prefix +
                    "/fonds/" +
                    encodeURIComponent(fonds) +
                    "/source-scopes?limit=20&offset=" +
                    offset +
                    (includeInactive ? "&include_inactive=true" : ""),
                "GET",
                undefined,
                signal,
            ),
        ).map(scope);
    }
    async scope(id: string, signal?: AbortSignal): Promise<ScopeDetail> {
        return scopeDetail(
            await this.request(
                prefix + "/source-scopes/" + encodeURIComponent(id),
                "GET",
                undefined,
                signal,
            ),
        );
    }
    async createScope(
        fonds: string,
        source_id: string,
        input: ScopeInput,
    ): Promise<ScopeDetail> {
        return scopeDetail(
            await this.request(
                prefix +
                    "/fonds/" +
                    encodeURIComponent(fonds) +
                    "/source-scopes",
                "POST",
                { source_id, ...input },
            ),
        );
    }
    async reviseScope(
        current: ScopeDetail,
        input: ScopeInput,
        active: boolean,
    ): Promise<ScopeDetail> {
        return scopeDetail(
            await this.request(
                prefix +
                    "/source-scopes/" +
                    encodeURIComponent(current.id) +
                    "/revisions",
                "POST",
                { expected_revision: current.revision, ...input, active },
            ),
        );
    }
    async directories(
        scopeId: string,
        path_components: string[],
        cursor: string | null = null,
        signal?: AbortSignal,
    ): Promise<DirectoryPage> {
        const r = object(
            await this.request(
                prefix +
                    "/source-scopes/" +
                    encodeURIComponent(scopeId) +
                    "/directories/list",
                "POST",
                { path_components, cursor, limit: 20 },
                signal,
            ),
        );
        return {
            scope_id: text(r.scope_id),
            path_components: components(r.path_components),
            directories: rows(r.directories).map((value) => {
                const d = object(value);
                return {
                    name: text(d.name),
                    path_components: components(d.path_components),
                };
            }),
            next_cursor: nullable(r.next_cursor),
            enumeration_complete: bool(r.enumeration_complete),
            partial: bool(r.partial),
            reason: nullable(r.reason),
        };
    }
    async createPreview(
        scope_id: string,
        path_components: string[],
        series_id: string | null,
    ): Promise<SourcePreview> {
        return preview(
            await this.request(prefix + "/source-previews", "POST", {
                scope_id,
                path_components,
                series_id,
            }),
        );
    }
    async preview(id: string, signal?: AbortSignal): Promise<SourcePreview> {
        return preview(
            await this.request(
                prefix + "/source-previews/" + encodeURIComponent(id),
                "GET",
                undefined,
                signal,
            ),
        );
    }
    async continuePreview(id: string, cursor: string): Promise<SourcePreview> {
        return preview(
            await this.request(
                prefix +
                    "/source-previews/" +
                    encodeURIComponent(id) +
                    "/continue",
                "POST",
                { cursor },
            ),
        );
    }
    async cancelPreview(id: string): Promise<SourcePreview> {
        return preview(
            await this.request(
                prefix +
                    "/source-previews/" +
                    encodeURIComponent(id) +
                    "/cancel",
                "POST",
                {},
            ),
        );
    }
    async observations(
        id: string,
        cursor: string | null = null,
        signal?: AbortSignal,
    ): Promise<ObservationPage> {
        const r = object(
            await this.request(
                prefix +
                    "/source-previews/" +
                    encodeURIComponent(id) +
                    "/entries/list",
                "POST",
                { cursor, limit: 20 },
                signal,
            ),
        );
        return {
            entries: rows(r.entries).map(observation),
            next_cursor: nullable(r.next_cursor),
        };
    }
}
