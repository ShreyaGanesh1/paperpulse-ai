export type SummaryLength = 'Short' | 'Medium' | 'Detailed'

export type SummaryRequest = {
  file: File
  length: SummaryLength
}

/** Future FastAPI boundary. The frontend deliberately reports unavailable backend work. */
export async function requestSummary({ file, length }: SummaryRequest): Promise<never> {
  void file
  void length
  throw new Error('Summarization requires the PaperPulse FastAPI backend.')
}
