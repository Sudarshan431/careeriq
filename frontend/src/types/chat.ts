export interface ChatThread {
  id: string;
  other_party_name: string;
  other_party_detail: string | null;
  job_title: string | null;
  last_message: string | null;
  last_message_at: string | null;
  unread_count: number;
}

export interface ChatMessage {
  id: string;
  body: string;
  sent_by_me: boolean;
  created_at: string | null;
  read: boolean;
}
