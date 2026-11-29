const baseUrl = import.meta.env.VITE_API_URL || "http://localhost:8000/api/v1";
export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}
export async function api<T>(
  path: string,
  options: RequestInit = {},
): Promise<T> {
  const token = localStorage.getItem("accessToken");
  let response: Response;
  try {
    response = await fetch(`${baseUrl}${path}`, {
      ...options,
      headers: {
        "Content-Type": "application/json",
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
        ...options.headers,
      },
    });
  } catch {
    throw new Error(
      "We couldn’t connect. Please try again in a moment.",
    );
  }
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    if (response.status === 401 && !path.startsWith("/auth/")) {
      localStorage.removeItem("accessToken");
      window.dispatchEvent(new Event("session-expired"));
    }
    throw new ApiError(
      response.status,
      typeof data?.detail === "string"
        ? data.detail
        : Array.isArray(data?.detail)
          ? data.detail.map((e: { msg: string }) => e.msg).join(". ")
          : "Request failed",
    );
  }
  return data as T;
}
export const errorMessage = (error: unknown) =>
  error instanceof Error ? error.message : "Something went wrong";
export type User = {
  id: number;
  full_name: string;
  email: string;
  is_admin: boolean;
  onboarding_completed: boolean;
  interests: string[];
};
export type AuthResult = { access_token: string; user: User };
export type Researcher = {
  id: number;
  name: string;
  initials: string;
  canImportPublications?: boolean;
  canRequestCollaboration?: boolean;
  isOwnProfile?: boolean;
  collaborationStatus?: "pending" | "accepted" | "declined";
  contactEmail?: string;
  saved?: boolean;
  institution: string;
  baseScore?: number;
  feedbackAdjustment?: number;
  department: string;
  areas: string[];
  publications: { title: string; source: string; abstract?: string; year?: string; doi?: string; journal?: string; url?: string }[];
  identities?: Identity[];
  keywords: { keyword: string; weight: number }[];
  expertiseTags: { tag: string; keywords: string[]; publicationCount: number }[];
  similarityScore: number;
  complementaryScore: number;
  scoreBreakdown: { lexical: number; concept: number; embedding: number | null; gapCoverage: number };
  scoringMethod: string;
  complementaryTopics: string[];
  scoreNote: string;
  match: number;
  whyRecommended: string;
  complementaryExpertise: string;
  bio: string;
  publicationCount: number;
  isDemo: boolean;
};

export type Identity = { provider: 'orcid' | 'scopus'; externalId: string; ownershipVerified: boolean; recordFound: boolean; lastImportAt: string | null };
export type ImportRun = { id: number; provider: string; status: string; importedCount: number; warnings: string[]; error: string | null; createdAt: string };
export type AcademicProfile = Researcher & { shareContactEmail: boolean; identities: Identity[]; importHistory: ImportRun[] };
export type AcademicStatus = { orcidOAuthConfigured: boolean; orcidPublicTokenConfigured: boolean; orcidSandbox: boolean; scopusConfigured: boolean; nlpBackend: string; maxPublications: number };
