export type Json =
  | string
  | number
  | boolean
  | null
  | { [key: string]: Json | undefined }
  | Json[];

export type SearchStatus = "in_progress" | "completed" | "failed";

export type SearchRow = {
  id: string;
  user_id: string;
  profile: Json;
  status: SearchStatus;
  result: Json | null;
  failure_message: string | null;
  created_at: string;
  completed_at: string | null;
};

export type Database = {
  public: {
    Tables: {
      scholarship_searches: {
        Row: SearchRow;
        Insert: Omit<SearchRow, "id" | "created_at" | "completed_at" | "result" | "failure_message"> &
          Partial<Pick<SearchRow, "completed_at" | "result" | "failure_message">>;
        Update: Partial<SearchRow>;
        Relationships: [];
      };
    };
    Views: { [_ in never]: never };
    Functions: { [_ in never]: never };
    Enums: { [_ in never]: never };
    CompositeTypes: { [_ in never]: never };
  };
};
