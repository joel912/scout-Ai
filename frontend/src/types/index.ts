export type TestSession = { id: string; target_url: string; status: string; current_url?: string | null; started_at: string; ended_at?: string | null; actions_count: number; pages: string[] };
export type Bug = { id: string; title: string; description: string; plain_title?: string; plain_explanation?: string; suggested_fix?: string; priority_label?: string; severity: string; confidence: string; page_url: string; created_at: string; screenshot_path?: string | null };
export type Event = { type: string; timestamp?: string; [key: string]: any };
