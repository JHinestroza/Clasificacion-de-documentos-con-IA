/** Typed processing client using the existing same-origin HTTPS/session transport. */
import type { Fonds } from "./models";

export type FieldType =
    "string" | "date" | "string_list" | "integer" | "number" | "boolean";
export interface MetadataField {
    key: string;
    label: string;
    type: FieldType;
    required: boolean;
    max_length: number;
    max_items: number;
    choices: string[];
}
export interface ProfileDefinition {
    name: string;
    instructions: string;
    fields: MetadataField[];
}
export interface MetadataProfile {
    id: string;
    version: number;
    active: boolean;
    created_at: string;
    definition: ProfileDefinition;
}
export interface ProcessingDocument {
    id: string;
    code: string;
    pages: number;
    state: string;
    job_id: string;
    attempt: number;
    reason: string | null;
    profile_version: number | null;
    created_at: string;
}
export interface Attempt {
    job_id: string;
    attempt: number;
    state: string;
    reason: string | null;
    model: string | null;
    profile_version: number | null;
    input_tokens: number;
    output_tokens: number;
}
export interface DocumentDetail {
    id: string;
    code: string;
    pages: number;
    can_read_content: boolean;
    attempts: Attempt[];
}
export interface ProcessingFailure {
    id: string;
    original_name: string;
    code: string | null;
    stage: string;
    reason: string;
    execution_state: string | null;
    created_at: string;
}
export type MetadataValue = string | string[] | number | boolean | null;
export interface MetadataResult {
    fields: Record<string, { value: MetadataValue; pages: number[] }>;
    warnings: string[];
}
export interface ProcessingOverview {
    fonds: Fonds[];
    model: string;
    enabled: boolean;
    key_configured: boolean | null;
    worker_deferred: boolean;
    payment_approval_required: boolean;
}
type Transport = (
    path: string,
    method?: string,
    body?: unknown,
    signal?: AbortSignal,
) => Promise<unknown>;
function invalid(): never {
    throw new Error("Invalid processing response");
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
    return typeof value === "number" && Number.isFinite(value) && value >= 0
        ? value
        : invalid();
}
function bool(value: unknown): boolean {
    return typeof value === "boolean" ? value : invalid();
}
function rows(value: unknown): unknown[] {
    return Array.isArray(value) ? value : invalid();
}
function nullable(value: unknown): string | null {
    return value === null ? null : text(value);
}
function definition(value: unknown): ProfileDefinition {
    const row = object(value);
    return {
        name: text(row.name),
        instructions: text(row.instructions),
        fields: rows(row.fields).map((v) => {
            const f = object(v),
                kind = text(f.type);
            if (
                ![
                    "string",
                    "date",
                    "string_list",
                    "integer",
                    "number",
                    "boolean",
                ].includes(kind)
            )
                invalid();
            return {
                key: text(f.key),
                label: text(f.label),
                type: kind as FieldType,
                required: bool(f.required),
                max_length: number(f.max_length),
                max_items: number(f.max_items),
                choices: rows(f.choices).map(text),
            };
        }),
    };
}

export class ProcessingApi {
    constructor(private readonly request: Transport) {}
    async overview(signal?: AbortSignal): Promise<ProcessingOverview> {
        const r = object(
            await this.request(
                "/processing/overview",
                "GET",
                undefined,
                signal,
            ),
        );
        return {
            model: text(r.model),
            enabled: bool(r.enabled),
            key_configured:
                r.key_configured === null ? null : bool(r.key_configured),
            worker_deferred: bool(r.worker_deferred),
            payment_approval_required:
                r.payment_approval_required === undefined
                    ? false
                    : bool(r.payment_approval_required),
            fonds: rows(r.fonds).map((v) => {
                const f = object(v);
                return {
                    id: text(f.id),
                    name: text(f.name),
                    storage_key: text(f.storage_key),
                    active: bool(f.active),
                    incoming_path: null,
                };
            }),
        };
    }
    async template(signal?: AbortSignal): Promise<ProfileDefinition> {
        return definition(
            await this.request(
                "/processing/template",
                "GET",
                undefined,
                signal,
            ),
        );
    }
    async profiles(
        fonds: string,
        signal?: AbortSignal,
    ): Promise<MetadataProfile[]> {
        return rows(
            await this.request(
                "/processing/fonds/" + encodeURIComponent(fonds) + "/profiles",
                "GET",
                undefined,
                signal,
            ),
        ).map((v) => {
            const r = object(v);
            return {
                id: text(r.id),
                version: number(r.version),
                active: bool(r.active),
                created_at: text(r.created_at),
                definition: definition(r.definition),
            };
        });
    }
    async saveProfile(
        fonds: string,
        value: ProfileDefinition,
        reason: string,
    ): Promise<void> {
        await this.request(
            "/processing/fonds/" + encodeURIComponent(fonds) + "/profiles",
            "POST",
            { definition: value, reason },
        );
    }
    async documents(
        fonds: string,
        offset: number,
        state: string,
        signal?: AbortSignal,
    ): Promise<ProcessingDocument[]> {
        return rows(
            await this.request(
                "/processing/fonds/" +
                    encodeURIComponent(fonds) +
                    "/documents?limit=20&offset=" +
                    offset +
                    "&state=" +
                    encodeURIComponent(state),
                "GET",
                undefined,
                signal,
            ),
        ).map((v) => {
            const r = object(v);
            return {
                id: text(r.id),
                code: text(r.code),
                pages: number(r.pages),
                state: text(r.state),
                job_id: text(r.job_id),
                attempt: number(r.attempt),
                reason: nullable(r.reason),
                profile_version:
                    r.profile_version === null
                        ? null
                        : number(r.profile_version),
                created_at: text(r.created_at),
            };
        });
    }
    async detail(id: string, signal?: AbortSignal): Promise<DocumentDetail> {
        const r = object(
            await this.request(
                "/processing/documents/" + encodeURIComponent(id),
                "GET",
                undefined,
                signal,
            ),
        );
        return {
            id: text(r.id),
            code: text(r.code),
            pages: number(r.pages),
            can_read_content: bool(r.can_read_content),
            attempts: rows(r.attempts).map((v) => {
                const a = object(v);
                return {
                    job_id: text(a.job_id),
                    attempt: number(a.attempt),
                    state: text(a.state),
                    reason: nullable(a.reason),
                    model: nullable(a.model),
                    profile_version:
                        a.profile_version === null
                            ? null
                            : number(a.profile_version),
                    input_tokens: number(a.input_tokens),
                    output_tokens: number(a.output_tokens),
                };
            }),
        };
    }
    async result(
        document: string,
        job: string,
        signal?: AbortSignal,
    ): Promise<{
        result: MetadataResult | null;
        labels: Record<string, string>;
    }> {
        const response = object(
            await this.request(
                "/processing/documents/" +
                    encodeURIComponent(document) +
                    "/results/" +
                    encodeURIComponent(job),
                "GET",
                undefined,
                signal,
            ),
        );
        const labels = Object.fromEntries(
            Object.entries(object(response.labels)).map(([k, v]) => [
                k,
                text(v),
            ]),
        );
        if (response.result === null) return { result: null, labels };
        const r = object(response.result);
        const fields = Object.fromEntries(
            Object.entries(object(r.fields)).map(([key, v]) => {
                const f = object(v),
                    value = f.value;
                if (!(
                    value === null ||
                    typeof value === "string" ||
                    typeof value === "boolean" ||
                    (typeof value === "number" && Number.isFinite(value)) ||
                    (Array.isArray(value) &&
                        value.every((x) => typeof x === "string"))
                ))
                    invalid();
                const pages = rows(f.pages).map(number);
                if (pages.some((p) => !Number.isInteger(p) || p < 1)) invalid();
                return [key, { value: value as MetadataValue, pages }];
            }),
        );
        return {
            result: { fields, warnings: rows(r.warnings).map(text) },
            labels,
        };
    }
    async failures(
        fonds: string,
        offset: number,
        signal?: AbortSignal,
    ): Promise<ProcessingFailure[]> {
        return rows(
            await this.request(
                "/processing/fonds/" +
                    encodeURIComponent(fonds) +
                    "/failures?limit=20&offset=" +
                    offset,
                "GET",
                undefined,
                signal,
            ),
        ).map((v) => {
            const r = object(v);
            return {
                id: text(r.id),
                original_name: text(r.original_name),
                code: nullable(r.code),
                stage: text(r.stage),
                reason: text(r.reason),
                execution_state: nullable(r.execution_state),
                created_at: text(r.created_at),
            };
        });
    }
    async failureAction(
        id: string,
        action: "retry" | "dismiss",
        reason: string,
    ): Promise<void> {
        await this.request(
            "/processing/failures/" + encodeURIComponent(id) + "/" + action,
            "POST",
            { reason },
        );
    }
}
