import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Route, Routes } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";
import { parseCrmLines, type CrmRow, type CrmSheetResponse, type CrmSheetsResponse } from "../api/crm";
import { ToastProvider } from "../components/Toasts";
import { jsonResponse, me, mockFetch, renderWithProviders } from "../test/helpers";
import { CrmSheetPage } from "./CrmSheetPage";
import { CrmSheetsPage } from "./CrmSheetsPage";

/**
 * CRM (09/11/2026): the real-estate branch's sheets. Since 02/12/2026 a sheet is the owner's leads sheet: the name, the
 * phone, commercial or residential, the project, the feedback, one of eight stages and the contact buttons. The manager makes
 * a sheet and writes its rows; the holder writes what the call taught and contacts. Every rule is the server's: what is held
 * here is that the page draws what the answer allows and sends exactly what the server reads.
 */

afterEach(() => {
  vi.unstubAllGlobals();
  localStorage.clear();
});

const posted = (calls: { url: string; init?: RequestInit }[], url: string) =>
  calls.filter((call) => call.url === url && call.init?.method === "POST").map((call) => JSON.parse(String(call.init?.body)));

const STATUSES: CrmSheetResponse["statuses"] = [
  { value: "fresh", ar: "عميل جديد", en: "Fresh lead" },
  { value: "no_answer_fresh", ar: "عميل جديد مردّش", en: "No answer - fresh lead" },
  { value: "follow_up", ar: "متابعة", en: "Follow up" },
  { value: "meeting", ar: "ميتنج", en: "Meeting" },
  { value: "follow_up_meeting", ar: "متابعة بعد الميتنج", en: "Follow up after meeting" },
  { value: "cancelled", ar: "إلغاء (مبقاش مهتم)", en: "Cancellation" },
  { value: "follow_up_no_answer", ar: "متابعة ومردّش", en: "Follow up - no answer" },
  { value: "follow_up_10_days", ar: "متابعة بعد 10 أيام", en: "Follow up after 10 days" },
];

const KINDS: CrmSheetResponse["kinds"] = [
  { value: "commercial", ar: "تجاري", en: "Commercial" },
  { value: "residential", ar: "سكني", en: "Residential" },
];

const COUNTS = {
  rows: 1,
  fresh: 1,
  no_answer_fresh: 0,
  follow_up: 0,
  meeting: 0,
  follow_up_meeting: 0,
  cancelled: 0,
  follow_up_no_answer: 0,
  follow_up_10_days: 0,
};

function row(over: Partial<CrmRow> = {}): CrmRow {
  return {
    id: 11,
    name: "Ahmed",
    phone: "01001234567",
    unit_kind: "",
    project: "",
    feedback: "",
    status: "fresh",
    due_on: "",
    due_now: false,
    chat: "",
    ...over,
  };
}

function sheet(over: Partial<CrmSheetResponse> = {}): CrmSheetResponse {
  return {
    ok: true,
    sheet: { id: 3, title: "New Cairo", assigned_to: { id: 7, name: "Agent" }, created_by: null, created_at: "", counts: COUNTS },
    rows: [row()],
    statuses: STATUSES,
    kinds: KINDS,
    can_manage: false,
    can_contact: true,
    holders: [],
    ...over,
  };
}

function serve(routes: Record<string, (url: URL, init?: RequestInit) => Response>, who: Record<string, unknown> = {}) {
  const mocked = mockFetch({ "/api/v1/me/": () => jsonResponse(me({ role: "crm", ...who })), ...routes });
  vi.stubGlobal("fetch", mocked.fn);
  return mocked;
}

function open(route: string) {
  return renderWithProviders(
    <ToastProvider>
      <Routes>
        <Route path="/crm" element={<CrmSheetsPage />} />
        <Route path="/crm/:id" element={<CrmSheetPage />} />
        <Route path="/chats/:code" element={<div>the chat</div>} />
        <Route path="/" element={<div>home page</div>} />
      </Routes>
    </ToastProvider>,
    { route },
  );
}

describe("a CRM sheet", () => {
  it("has the leads sheet's columns and eight stages, and the holder writes what the call taught but not the name", async () => {
    serve({ "/api/v1/crm/sheets/3/": () => jsonResponse(sheet()) });
    open("/crm/3");
    expect(await screen.findByText("Ahmed")).toBeInTheDocument();
    const heads = screen.getAllByRole("columnheader").map((cell) => cell.textContent);
    expect(heads).toEqual(["الاسم", "رقم التليفون", "تجاري / سكني", "اسم المشروع", "ملاحظات العميل", "الحالة", "التواصل"]);
    const status = screen.getByLabelText("الحالة");
    expect(within(status).getAllByRole("option").map((option) => option.textContent)).toEqual(STATUSES.map((one) => one.ar));
    expect(status).toHaveValue("fresh");
    expect(within(screen.getByLabelText("تجاري / سكني")).getAllByRole("option").map((option) => option.textContent)).toEqual(["—", "تجاري", "سكني"]);
    expect(screen.getByLabelText("اسم المشروع")).toBeInTheDocument();
    expect(screen.getByLabelText("ملاحظات العميل")).toBeInTheDocument();
    // The holder writes no row: no boxes for the name or the phone, no «ضيف صفوف», no delete.
    expect(screen.queryByLabelText("الاسم")).toBeNull();
    expect(screen.queryByText("ضيف صفوف")).toBeNull();
    expect(screen.queryByRole("button", { name: /امسح الصف/ })).toBeNull();
  });

  it("saves the stage as soon as it is picked", async () => {
    const mocked = serve({
      "/api/v1/crm/rows/11/save/": () => jsonResponse({ ok: true, row: row({ status: "meeting" }) }),
      "/api/v1/crm/sheets/3/": () => jsonResponse(sheet()),
    });
    open("/crm/3");
    await userEvent.selectOptions(await screen.findByLabelText("الحالة"), "meeting");
    await waitFor(() => expect(posted(mocked.calls, "/api/v1/crm/rows/11/save/")).toEqual([{ status: "meeting" }]));
  });

  it("saves the kind at once, and the project and the feedback when their box is left", async () => {
    const mocked = serve({
      "/api/v1/crm/rows/11/save/": () => jsonResponse({ ok: true, row: row() }),
      "/api/v1/crm/sheets/3/": () => jsonResponse(sheet()),
    });
    open("/crm/3");
    await userEvent.selectOptions(await screen.findByLabelText("تجاري / سكني"), "commercial");
    await userEvent.type(screen.getByLabelText("اسم المشروع"), "Palm Hills");
    await userEvent.type(screen.getByLabelText("ملاحظات العميل"), "budget 2M");
    await userEvent.tab();
    await waitFor(() =>
      expect(posted(mocked.calls, "/api/v1/crm/rows/11/save/")).toEqual([{ unit_kind: "commercial" }, { project: "Palm Hills" }, { feedback: "budget 2M" }]),
    );
  });

  it("shows the call-again day, and filters the leads whose day has come", async () => {
    serve({
      "/api/v1/crm/sheets/3/": () =>
        jsonResponse(
          sheet({
            rows: [
              row({ id: 11, name: "Ahmed", status: "follow_up_10_days", due_on: "01/12/2026", due_now: true }),
              row({ id: 12, name: "Mona", status: "follow_up_10_days", due_on: "20/12/2026", due_now: false }),
              row({ id: 13, name: "Omar", status: "meeting" }),
            ],
          }),
        ),
    });
    open("/crm/3");
    expect(await screen.findByText("كلّمه دلوقتي (من 01/12/2026)")).toBeInTheDocument();
    expect(screen.getByText("كلّمه يوم 20/12/2026")).toBeInTheDocument();
    await userEvent.selectOptions(screen.getByLabelText("اعرض"), "due");
    expect(screen.getByText("Ahmed")).toBeInTheDocument();
    expect(screen.queryByText("Mona")).toBeNull();
    expect(screen.queryByText("Omar")).toBeNull();
    await userEvent.selectOptions(screen.getByLabelText("اعرض"), "meeting");
    expect(screen.getByText("Omar")).toBeInTheDocument();
    expect(screen.queryByText("Ahmed")).toBeNull();
  });

  it("calls from the phone and opens the WhatsApp chat on the holder's number", async () => {
    const mocked = serve({
      "/api/v1/crm/rows/11/whatsapp/": () => jsonResponse({ ok: true, chat: "C-0042", row: row({ chat: "C-0042" }) }),
      "/api/v1/crm/sheets/3/": () => jsonResponse(sheet()),
    });
    open("/crm/3");
    expect(await screen.findByRole("link", { name: "اتصل" })).toHaveAttribute("href", "tel:01001234567");
    await userEvent.click(screen.getByRole("button", { name: "واتساب" }));
    expect(await screen.findByText("the chat")).toBeInTheDocument();
    expect(posted(mocked.calls, "/api/v1/crm/rows/11/whatsapp/")).toEqual([{}]);
  });

  it("says why WhatsApp cannot start the conversation, in the server's words", async () => {
    serve({
      "/api/v1/crm/rows/11/whatsapp/": () => jsonResponse({ ok: false, error: "needs_template", message: "لسه مفيش كلام بينك وبين الرقم ده", message_en: "x" }, 400),
      "/api/v1/crm/sheets/3/": () => jsonResponse(sheet()),
    });
    open("/crm/3");
    await userEvent.click(await screen.findByRole("button", { name: "واتساب" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("لسه مفيش كلام بينك وبين الرقم ده");
    expect(screen.queryByText("the chat")).toBeNull();
  });

  it("gives the manager no WhatsApp button on a sheet someone else holds, and the boxes to write the rows", async () => {
    const mocked = serve(
      {
        "/api/v1/crm/sheets/3/rows/": () => jsonResponse({ ok: true, rows: [] }),
        "/api/v1/crm/sheets/3/": () => jsonResponse(sheet({ can_manage: true, can_contact: false, holders: [{ id: 7, name: "Agent" }, { id: 8, name: "Boss" }] })),
      },
      { crm_manager: true },
    );
    open("/crm/3");
    expect(await screen.findByLabelText("الاسم")).toHaveValue("Ahmed");
    expect(screen.queryByRole("button", { name: "واتساب" })).toBeNull();
    await userEvent.type(screen.getByLabelText(/كل واحد في سطر/), "Mona, 01112223334{enter}Omar 01223334445");
    await userEvent.click(screen.getByRole("button", { name: "ضيف 2" }));
    await waitFor(() =>
      expect(posted(mocked.calls, "/api/v1/crm/sheets/3/rows/")).toEqual([
        {
          rows: [
            { name: "Mona", phone: "01112223334", unit_kind: "", project: "", feedback: "" },
            { name: "Omar", phone: "01223334445", unit_kind: "", project: "", feedback: "" },
          ],
        },
      ]),
    );
  });
});

describe("the CRM sheets", () => {
  const list = (over: Partial<CrmSheetsResponse> = {}): CrmSheetsResponse => ({
    ok: true,
    can_manage: false,
    holders: [],
    statuses: STATUSES,
    sheets: [{ id: 3, title: "New Cairo", assigned_to: { id: 7, name: "Agent" }, created_by: null, created_at: "09/11/2026", counts: { ...COUNTS, meeting: 1 } }],
    ...over,
  });

  it("lets the manager make a sheet for someone on the team", async () => {
    const mocked = serve(
      {
        "/api/v1/crm/sheets/new/": () => jsonResponse({ ok: true, sheet: { id: 9 } }),
        "/api/v1/crm/sheets/9/": () => jsonResponse(sheet({ rows: [] })),
        "/api/v1/crm/sheets/": () => jsonResponse(list({ can_manage: true, holders: [{ id: 7, name: "Agent" }] })),
      },
      { crm_manager: true },
    );
    open("/crm");
    await userEvent.type(await screen.findByLabelText("اسم الشيت"), "Zayed");
    await userEvent.selectOptions(screen.getByLabelText("صاحب الشيت"), "7");
    await userEvent.click(screen.getByRole("button", { name: "اعمل الشيت" }));
    await waitFor(() => expect(posted(mocked.calls, "/api/v1/crm/sheets/new/")).toEqual([{ title: "Zayed", assigned_to: 7 }]));
  });

  it("shows a CRM person their sheets without the box that makes one", async () => {
    serve({ "/api/v1/crm/sheets/": () => jsonResponse(list()) });
    open("/crm");
    expect(await screen.findByText("New Cairo")).toBeInTheDocument();
    expect(screen.queryByText("شيت جديد")).toBeNull();
  });

  it("sends anyone off the CRM team home", async () => {
    serve({ "/api/v1/crm/sheets/": () => jsonResponse(list()) }, { role: "sales" });
    open("/crm");
    expect(await screen.findByText("home page")).toBeInTheDocument();
  });
});

describe("pasted lines", () => {
  it("reads a name and a number from a tab, a comma or spaces, in either order", () => {
    const bare = { unit_kind: "", project: "", feedback: "" };
    expect(parseCrmLines("Mona\t01112223334\n01223334445, Omar\nأحمد علي 0100 123 4567\n\n")).toEqual([
      { name: "Mona", phone: "01112223334", ...bare },
      { name: "Omar", phone: "01223334445", ...bare },
      { name: "أحمد علي", phone: "0100 123 4567", ...bare },
    ]);
  });

  it("reads the kind, the project and the feedback by what the cells hold", () => {
    expect(parseCrmLines("Mona\tسكني\t01112223334\tPalm Hills\tbudget 2M\tcash\nCommercial, Omar, 01223334445, Zayed Mall")).toEqual([
      { name: "Mona", phone: "01112223334", unit_kind: "residential", project: "Palm Hills", feedback: "budget 2M - cash" },
      { name: "Omar", phone: "01223334445", unit_kind: "commercial", project: "Zayed Mall", feedback: "" },
    ]);
  });
});
