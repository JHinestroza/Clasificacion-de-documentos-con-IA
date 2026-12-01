/** Series and administrative history over the existing verified session transport. */
export interface SeriesRevision {
    id: string;
    fonds_id: string;
    revision: number;
    name: string;
    active: boolean;
    actor_id: string;
    created_at: string;
    reason: string;
}
export interface DocumentContext {
    document_id: string;
    fonds_id: string;
    revision: number;
    series_id: string | null;
    series_revision: number | null;
    series_name: string | null;
    series_current_name: string | null;
    series_active: boolean | null;
    box_number: string | null;
    folder_number: string | null;
    folder_name: string | null;
    document_number: string | null;
    actor_id: string | null;
    created_at: string | null;
    reason: string | null;
}
export interface ContextInput {
    expected_revision: number;
    series_id: string | null;
    box_number: string | null;
    folder_number: string | null;
    folder_name: string | null;
    document_number: string | null;
    reason: string;
}
type Transport = (
    path: string,
    method?: string,
    body?: unknown,
    signal?: AbortSignal,
) => Promise<unknown>;
function invalid(): never {
    throw new Error("Invalid administrative response");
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
function bool(value: unknown): boolean {
    return typeof value === "boolean" ? value : invalid();
}
function nullable(value: unknown): string | null {
    return value === null ? null : text(value);
}
function rows(value: unknown): unknown[] {
    return Array.isArray(value) ? value : invalid();
}
function series(value: unknown): SeriesRevision {
    const row = object(value);
    return {
        id: text(row.id),
        fonds_id: text(row.fonds_id),
        revision: number(row.revision),
        name: text(row.name),
        active: bool(row.active),
        actor_id: text(row.actor_id),
        created_at: text(row.created_at),
        reason: text(row.reason),
    };
}
function context(value: unknown): DocumentContext {
    const row = object(value);
    return {
        document_id: text(row.document_id),
        fonds_id: text(row.fonds_id),
        revision: number(row.revision),
        series_id: nullable(row.series_id),
        series_revision:
            row.series_revision === null ? null : number(row.series_revision),
        series_name: nullable(row.series_name),
        series_current_name: nullable(row.series_current_name),
        series_active:
            row.series_active === null ? null : bool(row.series_active),
        box_number: nullable(row.box_number),
        folder_number: nullable(row.folder_number),
        folder_name: nullable(row.folder_name),
        document_number: nullable(row.document_number),
        actor_id: nullable(row.actor_id),
        created_at: nullable(row.created_at),
        reason: nullable(row.reason),
    };
}
const prefix = "/ingestion";
export class ArchivalApi {
    constructor(private readonly request: Transport) {}
    async series(
        fonds: string,
        offset = 0,
        signal?: AbortSignal,
    ): Promise<SeriesRevision[]> {
        return rows(
            await this.request(
                prefix +
                    "/fonds/" +
                    encodeURIComponent(fonds) +
                    "/series?limit=20&offset=" +
                    offset,
                "GET",
                undefined,
                signal,
            ),
        ).map(series);
    }
    async createSeries(
        fonds: string,
        name: string,
        reason: string,
    ): Promise<SeriesRevision> {
        return series(
            await this.request(
                prefix + "/fonds/" + encodeURIComponent(fonds) + "/series",
                "POST",
                { name, reason },
            ),
        );
    }
    async reviseSeries(
        id: string,
        expected_revision: number,
        name: string,
        active: boolean,
        reason: string,
    ): Promise<SeriesRevision> {
        return series(
            await this.request(
                prefix + "/series/" + encodeURIComponent(id) + "/revisions",
                "POST",
                { expected_revision, name, active, reason },
            ),
        );
    }
    async seriesHistory(
        id: string,
        offset = 0,
        signal?: AbortSignal,
    ): Promise<SeriesRevision[]> {
        return rows(
            await this.request(
                prefix +
                    "/series/" +
                    encodeURIComponent(id) +
                    "/revisions?limit=20&offset=" +
                    offset,
                "GET",
                undefined,
                signal,
            ),
        ).map(series);
    }
    async context(
        document: string,
        signal?: AbortSignal,
    ): Promise<DocumentContext> {
        return context(
            await this.request(
                prefix +
                    "/documents/" +
                    encodeURIComponent(document) +
                    "/context",
                "GET",
                undefined,
                signal,
            ),
        );
    }
    async saveContext(
        document: string,
        input: ContextInput,
    ): Promise<DocumentContext> {
        return context(
            await this.request(
                prefix +
                    "/documents/" +
                    encodeURIComponent(document) +
                    "/context",
                "PUT",
                input,
            ),
        );
    }
    async contextHistory(
        document: string,
        offset = 0,
        signal?: AbortSignal,
    ): Promise<DocumentContext[]> {
        return rows(
            await this.request(
                prefix +
                    "/documents/" +
                    encodeURIComponent(document) +
                    "/context/revisions?limit=20&offset=" +
                    offset,
                "GET",
                undefined,
                signal,
            ),
        ).map(context);
    }
}
