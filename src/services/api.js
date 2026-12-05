export const API_BASE_URL =
  import.meta.env.VITE_API_URL || "http://127.0.0.1:5000/api/v1";

const authHeaders = (extraHeaders = {}) => {
  const token =
    sessionStorage.getItem("aetheris_access_token") ||
    localStorage.getItem("aetheris_access_token");
  return {
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
    ...extraHeaders
  };
};

const parseResponse = async (response) => {
  const rawText = await response.text();
  let data = {};

  if (rawText) {
    try {
      data = JSON.parse(rawText);
    } catch {
      if (response.ok) {
        data = {};
      } else {
        const snippet = rawText.replace(/<[^>]*>/g, " ").replace(/\s+/g, " ").trim().slice(0, 180);
        const parseError = new Error(
          `HTTP ${response.status} ${response.statusText}${snippet ? `: ${snippet}` : ""}`
        );
        parseError.status = response.status;
        throw parseError;
      }
    }
  }

  if (!response.ok) {
    const serverMessage =
      (typeof data === "object" && data !== null && (data.message || data.detail || data.error)) ||
      `HTTP ${response.status} ${response.statusText || "Request failed"}`;
    const requestError = new Error(serverMessage);
    requestError.status = response.status;
    requestError.data = data;
    throw requestError;
  }

  return data;
};

const request = async (path, { body, method = "GET" } = {}) => {
  let response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      method,
      headers: authHeaders(
        body === undefined ? {} : { "Content-Type": "application/json" }
      ),
      ...(body === undefined ? {} : { body: JSON.stringify(body) })
    });
  } catch (error) {
    if (error instanceof TypeError) {
      throw new Error(
        `Cannot reach the API at ${API_BASE_URL}. Start the Flask backend and verify VITE_API_URL and CORS_ORIGINS.`
      );
    }
    throw error;
  }
  return parseResponse(response);
};

const projectPath = (projectId) =>
  `/projects/${encodeURIComponent(projectId)}`;

const clearStoredSession = () => {
  for (const storage of [sessionStorage, localStorage]) {
    storage.removeItem("aetheris_access_token");
    storage.removeItem("aetheris_user");
    storage.removeItem("aetheris_role");
  }
};

export const api = {
  login: ({ identifier, password, otp, role }) =>
    request("/auth/login", {
      method: "POST",
      body: {
        identifier: identifier.trim(),
        email: identifier.includes("@") ? identifier.trim() : undefined,
        password,
        otp,
        role
      }
    }),

  register: (account) =>
    request("/auth/register", { method: "POST", body: account }),

  requestLoginOtp: ({ identifier, role }) =>
    request("/auth/otp/request", {
      method: "POST",
      body: { identifier: identifier.trim(), role }
    }),

  getCurrentUser: async () => {
    const response = await request("/auth/me");
    return response.user;
  },

  logout: async () => {
    try {
      return await request("/auth/logout", { method: "POST", body: {} });
    } finally {
      clearStoredSession();
    }
  },

  generateSkillQuestions: (skills) =>
    request("/skill-assessment/generate", {
      method: "POST",
      body: { skills }
    }),

  submitSkillAssessment: (assessment_id, answers) =>
    request("/skill-assessment/submit", {
      method: "POST",
      body: { assessment_id, answers }
    }),

  getProjectSamples: () =>
    request("/projects/seed-samples").then((response) => response.samples || []),

  getSampleProjects: () =>
    request("/projects/seed-samples").then((response) => response.samples || []),

  bootstrapProject: async (payload) => {
    const response = await request("/projects/bootstrap", {
      method: "POST",
      body: payload
    });
    return response.project;
  },

  generateProjectBlueprint: async (payload) => {
    const response = await request("/projects/bootstrap", {
      method: "POST",
      body: payload
    });
    return response.project;
  },

  getProjects: async () => {
    const response = await request("/projects");
    return response.projects || [];
  },

  getProject: (projectId) => request(projectPath(projectId)),

  getProjectDetails: (projectId) => request(projectPath(projectId)),

  updateMilestone: async (projectId, weekNumber, payload) => {
    const response = await request(
      `${projectPath(projectId)}/milestones/${weekNumber}`,
      { method: "PATCH", body: payload }
    );
    return response.project;
  },

  updateProjectMilestone: async (projectId, weekNumber, payload) => {
    const response = await request(
      `${projectPath(projectId)}/milestones/${weekNumber}`,
      { method: "PATCH", body: payload }
    );
    return response.project;
  },

  submitCheckin: (projectId, payload) =>
    request(`${projectPath(projectId)}/checkin`, {
      method: "POST",
      body: payload
    }),

  submitProjectCheckin: (projectId, payload) =>
    request(`${projectPath(projectId)}/checkin`, {
      method: "POST",
      body: payload
    }),

  askMentor: (projectId, payload) =>
    request(`${projectPath(projectId)}/checkin`, {
      method: "POST",
      body: payload
    }),

  generateDocument: async (projectId, docType) => {
    const response = await request(`${projectPath(projectId)}/documents`, {
      method: "POST",
      body: { doc_type: docType }
    });
    return response.document;
  },

  generateProjectDocument: async (projectId, docType) => {
    const response = await request(`${projectPath(projectId)}/documents`, {
      method: "POST",
      body: { doc_type: docType }
    });
    return response.document;
  },

  generateProjectReport: async (projectId, docType) => {
    const response = await request(`${projectPath(projectId)}/documents`, {
      method: "POST",
      body: { doc_type: docType }
    });
    return response.document;
  },

  getDashboardSummary: () => request("/dashboard/summary"),

  provisionFaculty: (payload) =>
    request("/admin/faculty", { method: "POST", body: payload })
};