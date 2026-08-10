import { act, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { apiClient } from "../../lib/apiClient";
import type {
  AnnuityRecord,
  ClaimComparisonSummary,
  ClassificationSuggestion,
  ClientAccount,
  DeadlineUrgency,
  DraftRecord,
  EpatsChecklist,
  FileClassification,
  FileDetail,
  PriorArtSearchSummary,
} from "../../types";
import { FileDetailPage } from "./FileDetailPage";

// --- Mocks ---

// The apiClient mock routes every call to a stub. Tests can override the
// return value for a specific path by re-assigning a property on the mock.
const stubFile: FileDetail = {
  id: "file-1",
  application_no: "2024/12345",
  title: "Test patent",
  status: "pending",
  filing_date: "2024-01-15",
  applicant: "Test Corp",
  inventor: "Test Inventor",
  ip_type: "patent",
  client_user_id: null,
  created_at: "2024-01-15T00:00:00Z",
  documents: [
    {
      id: "doc-1",
      document_type: "petition",
      original_filename: "petition.pdf",
      processed_status: "pending",
      processing_error: null,
      ocr_text: null,
      extracted_data: null,
      upload_date: "2024-01-15T00:00:00Z",
    },
  ],
  deadlines: [],
};

const stubDrafts: DraftRecord[] = [];
const stubAnnuities: AnnuityRecord[] = [];
const stubChecklists: EpatsChecklist[] = [];
const stubPriorArt: PriorArtSearchSummary[] = [];
const stubClassification: FileClassification = {
  ipc_classes: [],
  cpc_classes: [],
};
const stubSuggestions: ClassificationSuggestion[] = [];
const stubClaimComparisons: ClaimComparisonSummary[] = [];
const stubClients: ClientAccount[] = [];
const stubUrgency: DeadlineUrgency = {
  overdue: 0,
  due_today: 0,
  due_within_7_days: 0,
  due_within_30_days: 0,
};

// Track the WebSocket listener so the test can simulate incoming messages.
let wsListener: ((msg: unknown) => void) | null = null;

vi.mock("../../lib/apiClient", () => ({
  apiClient: {
    get: vi.fn((path: string) => {
      if (path === "/files/file-1") return Promise.resolve(stubFile);
      if (path === "/files/file-1/drafts") return Promise.resolve(stubDrafts);
      if (path === "/api/annuities/file-1")
        return Promise.resolve(stubAnnuities);
      if (path.startsWith("/api/epats-checklists"))
        return Promise.resolve(stubChecklists);
      if (path.startsWith("/api/prior-art/searches"))
        return Promise.resolve(stubPriorArt);
      if (path.endsWith("/classification"))
        return Promise.resolve(stubClassification);
      if (path.endsWith("/classification/suggestions"))
        return Promise.resolve(stubSuggestions);
      if (path.endsWith("/claim-comparisons"))
        return Promise.resolve(stubClaimComparisons);
      if (path === "/clients") return Promise.resolve(stubClients);
      if (path === "/deadlines/urgency") return Promise.resolve(stubUrgency);
      return Promise.resolve(null);
    }),
    post: vi.fn(() => Promise.resolve({})),
    patch: vi.fn(() => Promise.resolve({})),
    put: vi.fn(() => Promise.resolve({})),
    delete: vi.fn(() => Promise.resolve({})),
    postNoRedirect: vi.fn(() => Promise.resolve({})),
  },
  getToken: vi.fn(() => "test-token"),
  setToken: vi.fn(),
  clearToken: vi.fn(),
  apiBaseUrl: vi.fn(() => ""),
}));

vi.mock("../../lib/ws", () => ({
  subscribeWebSocket: vi.fn((listener: (msg: unknown) => void) => {
    wsListener = listener;
    return () => {
      wsListener = null;
    };
  }),
  connectWebSocket: vi.fn(),
  closeWebSocket: vi.fn(),
}));

vi.mock("../../context/AuthContext", () => ({
  useAuth: () => ({
    user: {
      user_id: "u1",
      email: "staff@test.com",
      firm_id: "f1",
      firm_name: "Test Firm",
      role: "staff",
    },
    loading: false,
    login: vi.fn(),
    logout: vi.fn(),
  }),
  AuthProvider: ({ children }: { children: React.ReactNode }) => children,
}));

// --- Helper ---

function renderPage() {
  return render(
    <MemoryRouter initialEntries={["/files/file-1"]}>
      <Routes>
        <Route path="/files/:id" element={<FileDetailPage />} />
      </Routes>
    </MemoryRouter>,
  );
}

// --- Tests ---

beforeEach(() => {
  wsListener = null;
});

afterEach(() => {
  wsListener = null;
});

describe("FileDetailPage smoke test", () => {
  it("renders all six section headings", async () => {
    renderPage();
    // Belgeler, Süreler, EPATS işlemleri, Sınıflandırma, Taslaklar are <h2>.
    // Öneriler is split into two <h2> subsections: prior-art + claim comparison.
    await waitFor(() => {
      expect(
        screen.getByRole("heading", { level: 2, name: "Belgeler" }),
      ).toBeInTheDocument();
    });
    expect(
      screen.getByRole("heading", { level: 2, name: "Süreler" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("heading", { level: 2, name: "EPATS işlemleri" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("heading", { level: 2, name: "Sınıflandırma" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("heading", {
        level: 2,
        name: "Önceki teknik araştırması",
      }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("heading", { level: 2, name: "İstem karşılaştırma" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("heading", { level: 2, name: "Taslaklar" }),
    ).toBeInTheDocument();
  });

  it("renders the file header with the application number", async () => {
    renderPage();
    // The application number is rendered inside a <p> that also contains the
    // status label and IP type badge, so use a function matcher.
    await waitFor(() => {
      expect(
        screen.getByText((content, element) => {
          return element?.tagName === "P" && content.includes("2024/12345");
        }),
      ).toBeInTheDocument();
    });
  });

  it("updates document status on document_processed WebSocket message", async () => {
    renderPage();
    // Wait for the document to render with "pending" status.
    await waitFor(() => {
      expect(screen.getByText("petition.pdf")).toBeInTheDocument();
    });
    // The StatusTag for pending shows "İşleniyor".
    expect(screen.getByText("İşleniyor")).toBeInTheDocument();

    // Simulate a document_processed WebSocket message. The handler calls
    // setFile (optimistic) then loadFile() (reload). Mutate the stub so the
    // reload also reflects the new status, otherwise the reverts to "pending".
    await waitFor(() => {
      expect(wsListener).not.toBeNull();
    });
    stubFile.documents[0].processed_status = "processed";
    act(() => {
      wsListener!({
        type: "document_processed",
        document_id: "doc-1",
        processed_status: "processed",
      });
    });

    // The status tag should now show "İşlendi" (the label for "processed").
    await waitFor(() => {
      expect(screen.getByText("İşlendi")).toBeInTheDocument();
    });
  });

  it("reloads drafts on draft_ready WebSocket message", async () => {
    const mockGet = vi.mocked(apiClient.get);
    renderPage();
    await waitFor(() => {
      expect(
        screen.getByRole("heading", { level: 2, name: "Taslaklar" }),
      ).toBeInTheDocument();
    });

    // Clear the mock call history after initial load.
    mockGet.mockClear();

    // Simulate a draft_ready WebSocket message.
    await waitFor(() => {
      expect(wsListener).not.toBeNull();
    });
    act(() => {
      wsListener!({
        type: "draft_ready",
        draft_id: "draft-1",
        file_id: "file-1",
      });
    });

    // The drafts endpoint should be called again (reload).
    await waitFor(() => {
      expect(mockGet).toHaveBeenCalledWith("/files/file-1/drafts");
    });
  });
});
