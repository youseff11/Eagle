import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "./client";

/**
 * The CRM sheets of the real-estate branch (`/api/v1/crm/`, `dashboard/api_crm.py`), nothing to do with the B2B / B2C sheets.
 * The CRM manager makes a sheet for one of the team; the sheet is the owner's leads sheet (02/12/2026): the name, the phone,
 * commercial or residential, the project, the lead's feedback, the stage and the contact buttons. Who may do what is the
 * server's (`crm.py`): the page draws what the answer says (`can_manage`, `can_contact`).
 */

export type CrmStatus =
  | "fresh"
  | "no_answer_fresh"
  | "follow_up"
  | "meeting"
  | "follow_up_meeting"
  | "cancelled"
  | "follow_up_no_answer"
  | "follow_up_10_days";

export type CrmUnitKind = "" | "commercial" | "residential";

export interface CrmPerson {
  id: number;
  name: string;
}

export interface CrmStatusChoice {
  value: CrmStatus;
  ar: string;
  en: string;
}

export interface CrmKindChoice {
  value: Exclude<CrmUnitKind, "">;
  ar: string;
  en: string;
}

export interface CrmSheet {
  id: number;
  title: string;
  assigned_to: CrmPerson | null;
  created_by: CrmPerson | null;
  created_at: string;
  counts: Record<"rows" | CrmStatus, number>;
}

export interface CrmRow {
  id: number;
  name: string;
  phone: string;
  unit_kind: CrmUnitKind;
  project: string;
  feedback: string;
  status: CrmStatus;
  /** A lead who asked to be called again after 10 days: the day it is due (dd/mm/yyyy), or `""` for any other stage. */
  due_on: string;
  /** That day has come. */
  due_now: boolean;
  /** The client code of the chat the WhatsApp button opened, or `""`. */
  chat: string;
}

export interface CrmSheetsResponse {
  ok: true;
  can_manage: boolean;
  holders: CrmPerson[];
  statuses: CrmStatusChoice[];
  sheets: CrmSheet[];
}

export interface CrmSheetResponse {
  ok: true;
  sheet: CrmSheet;
  rows: CrmRow[];
  statuses: CrmStatusChoice[];
  kinds: CrmKindChoice[];
  can_manage: boolean;
  can_contact: boolean;
  holders: CrmPerson[];
}

const KEY = ["crm"] as const;

/** What a row save may carry: the holder's fields, and the name and the phone for the manager. */
export interface CrmRowValues {
  status?: CrmStatus;
  unit_kind?: CrmUnitKind;
  project?: string;
  feedback?: string;
  name?: string;
  phone?: string;
}

export interface CrmNewRow {
  name: string;
  phone: string;
  unit_kind: CrmUnitKind;
  project: string;
  feedback: string;
}

export function useCrmSheets(enabled = true) {
  return useQuery({ queryKey: [...KEY, "sheets"], queryFn: () => api<CrmSheetsResponse>("/api/v1/crm/sheets/"), enabled });
}

export function useCrmSheet(id: number) {
  return useQuery({ queryKey: [...KEY, "sheet", id], queryFn: () => api<CrmSheetResponse>(`/api/v1/crm/sheets/${id}/`), enabled: id > 0 });
}

/** Every write asks the CRM sheets again: a status moves the counts on the list too. */
function useCrmWrite<V, R>(run: (values: V) => Promise<R>) {
  const client = useQueryClient();
  return useMutation({ mutationFn: run, onSuccess: () => client.invalidateQueries({ queryKey: KEY }) });
}

export function useCreateCrmSheet() {
  return useCrmWrite((values: { title: string; assigned_to: number }) =>
    api<{ ok: boolean; sheet: CrmSheet }>("/api/v1/crm/sheets/new/", { json: values }),
  );
}

export function useSaveCrmSheet(id: number) {
  return useCrmWrite((values: { title?: string; assigned_to?: number }) =>
    api<{ ok: boolean; sheet: CrmSheet }>(`/api/v1/crm/sheets/${id}/save/`, { json: values }),
  );
}

export function useDeleteCrmSheet() {
  return useCrmWrite((id: number) => api<{ ok: boolean }>(`/api/v1/crm/sheets/${id}/delete/`, { json: {} }));
}

export function useAddCrmRows(id: number) {
  return useCrmWrite((rows: CrmNewRow[]) =>
    api<{ ok: boolean; rows: CrmRow[] }>(`/api/v1/crm/sheets/${id}/rows/`, { json: { rows } }),
  );
}

export function useSaveCrmRow() {
  return useCrmWrite(({ id, ...values }: { id: number } & CrmRowValues) =>
    api<{ ok: boolean; row: CrmRow }>(`/api/v1/crm/rows/${id}/save/`, { json: values }),
  );
}

export function useDeleteCrmRow() {
  return useCrmWrite((id: number) => api<{ ok: boolean }>(`/api/v1/crm/rows/${id}/delete/`, { json: {} }));
}

export function useCrmWhatsapp() {
  return useCrmWrite((id: number) => api<{ ok: boolean; chat: string; row: CrmRow }>(`/api/v1/crm/rows/${id}/whatsapp/`, { json: {} }));
}

/** A cell that says commercial or residential, in either language. */
export function unitKindOf(cell: string): CrmUnitKind {
  const word = cell.trim().toLowerCase();
  if (/^(تجاري|تجارى|commercial)$/.test(word)) return "commercial";
  if (/^(سكني|سكنى|residential)$/.test(word)) return "residential";
  return "";
}

const PHONE_CELL = /^\+?[\d\s\-()]{6,}$/;

/**
 * Pasted or typed lines as rows: one person a line. Cells split by a tab (a pasted spreadsheet), a comma or a semicolon are
 * read by what they hold, not where they stand: the number is the cell made of digits, `+`, spaces and dashes, «تجاري» /
 * «سكني» (or commercial / residential) is the kind, and the other cells are, in order, the name, the project and the feedback.
 * A line of one cell is a name and a number in either order.
 */
export function parseCrmLines(text: string): CrmNewRow[] {
  const out: CrmNewRow[] = [];
  for (const raw of text.split(/\r?\n/)) {
    const line = raw.trim();
    if (!line) continue;
    const cells = line.split(/\t|,|،|؛|;/).map((cell) => cell.trim()).filter(Boolean);
    const row: CrmNewRow = { name: "", phone: "", unit_kind: "", project: "", feedback: "" };
    if (cells.length > 1) {
      const words: string[] = [];
      for (const cell of cells) {
        if (!row.phone && PHONE_CELL.test(cell)) row.phone = cell;
        else if (!row.unit_kind && unitKindOf(cell)) row.unit_kind = unitKindOf(cell);
        else words.push(cell);
      }
      row.name = words[0] ?? "";
      row.project = words[1] ?? "";
      row.feedback = words.slice(2).join(" - ");
    } else {
      const found = line.match(/\+?\d[\d\s\-()]{5,}\d/);
      row.phone = found ? found[0].trim() : "";
      row.name = (found ? line.replace(found[0], " ") : line).replace(/\s+/g, " ").trim();
    }
    if (row.name || row.phone) out.push(row);
  }
  return out;
}

/** A number for the phone's dialler: digits and a leading `+`. */
export function dialable(phone: string): string {
  const trimmed = phone.trim();
  const digits = trimmed.replace(/[^\d]/g, "");
  return trimmed.startsWith("+") ? `+${digits}` : digits;
}
