export type ConfidenceLevel = "verified" | "partial" | "unavailable";
export type InspectionStatus = "verified" | "partial" | "permission_denied" | "unavailable" | "error";

export interface InspectionMetadata {
  source: string | null;
  sources_checked: string[];
  confidence: ConfidenceLevel;
  status: InspectionStatus;
  collected_at: string;
  duration_ms: number | null;
  warnings: string[];
  missing_permissions: string[];
  unavailable_reason: string | null;
}

export interface CPUInfo {
  manufacturer: string | null;
  model: string | null;
  architecture: string | null;
  physical_cores: number | null;
  logical_processors: number | null;
  threads_per_core: number | null;
  sockets: number | null;
  current_frequency_mhz: number | null;
  min_frequency_mhz: number | null;
  max_frequency_mhz: number | null;
  utilization_percent: number | null;
  per_core_utilization: number[];
  virtualization: string | null;
  l1_cache: string | null;
  l2_cache: string | null;
  l3_cache: string | null;
  flags: string[];
  metadata: InspectionMetadata;
}

export interface MemoryInfo {
  installed_bytes: number | null;
  installed_gb: number | null;
  usable_os_bytes: number | null;
  usable_os_gb: number | null;
  available_bytes: number | null;
  available_gb: number | null;
  used_bytes: number | null;
  used_gb: number | null;
  free_bytes: number | null;
  free_gb: number | null;
  utilization_percent: number | null;
  swap_total_gb: number | null;
  swap_used_gb: number | null;
  swap_free_gb: number | null;
  memory_type: string | null;
  speed_mt_s: number | null;
  memory_slots_total: number | null;
  memory_slots_populated: number | null;
  memory_slots_empty: number | null;
  maximum_supported_gb: number | null;
  maximum_capacity_source: string | null;
  note_installed_vs_usable: string | null;
  metadata: InspectionMetadata;
}

export interface MemorySlot {
  locator: string;
  bank_locator: string | null;
  populated: boolean;
  size_gb: number | null;
  memory_type: string | null;
  form_factor: string | null;
  speed_mt_s: number | null;
  configured_speed_mt_s: number | null;
  manufacturer: string | null;
  part_number: string | null;
}

export interface MemorySlotsInfo {
  total_slots: number | null;
  populated_slots: number | null;
  empty_slots: number | null;
  maximum_supported_gb: number | null;
  error_correction: string | null;
  slots: MemorySlot[];
  dmi_accessible: boolean;
  permission_guidance: string | null;
  metadata: InspectionMetadata;
}

export interface StoragePartition {
  name: string;
  device_path: string | null;
  mountpoint: string | null;
  filesystem: string | null;
  size_gb: number | null;
  used_gb: number | null;
  free_gb: number | null;
  utilization_percent: number | null;
}

export interface StorageDevice {
  name: string;
  device_path: string | null;
  model: string | null;
  vendor: string | null;
  capacity_gb: number | null;
  transport: string | null;
  media_type: "NVMe SSD" | "SATA SSD" | "SSD" | "HDD" | "Removable" | "Unknown";
  rotational: boolean | null;
  removable: boolean | null;
  smart_health: string | null;
  partitions: StoragePartition[];
}

export interface StorageInfo {
  devices: StorageDevice[];
  total_physical_gb: number | null;
  total_mounted_gb: number | null;
  used_mounted_gb: number | null;
  free_mounted_gb: number | null;
  nvme_count: number;
  sata_ssd_count: number;
  hdd_count: number;
  metadata: InspectionMetadata;
}

export interface GPUDevice {
  index: number;
  manufacturer: string | null;
  model: string | null;
  pci_slot: string | null;
  pci_device_id: string | null;
  classification: "integrated" | "discrete" | "virtual" | "unknown";
  driver: string | null;
  vram_total_mb: number | null;
  vram_used_mb: number | null;
  vram_note: string | null;
  utilization_percent: number | null;
  temperature_c: number | null;
}

export interface GPUInfo {
  gpus: GPUDevice[];
  gpu_count: number;
  has_discrete_gpu: boolean;
  cuda_available_hint: boolean;
  metadata: InspectionMetadata;
}

export interface MotherboardInfo {
  manufacturer: string | null;
  product_name: string | null;
  version: string | null;
  chassis_type: string | null;
  serial_redacted: boolean;
  serial_available: boolean;
  metadata: InspectionMetadata;
}

export interface BIOSInfo {
  vendor: string | null;
  version: string | null;
  release_date: string | null;
  uefi_boot: boolean | null;
  secure_boot: string | null;
  firmware_revision: string | null;
  metadata: InspectionMetadata;
}

export interface SystemInfo {
  hostname: string | null;
  system_vendor: string | null;
  product_name: string | null;
  product_family: string | null;
  sku_number: string | null;
  uptime_seconds: number | null;
  uptime_human: string | null;
  boot_time: string | null;
  is_virtual_machine: boolean | null;
  hypervisor: string | null;
  metadata: InspectionMetadata;
}

export interface NetworkInterfaceInfo {
  name: string;
  is_up: boolean | null;
  speed_mbps: number | null;
  mtu: number | null;
  interface_type: "ethernet" | "wifi" | "loopback" | "virtual" | "unknown";
  driver: string | null;
  pci_description: string | null;
  ipv4_addresses: string[];
}

export interface NetworkHardwareInfo {
  interfaces: NetworkInterfaceInfo[];
  pci_controllers: string[];
  metadata: InspectionMetadata;
}

export interface ThermalSensor {
  label: string;
  source: string;
  current_c: number | null;
  high_c: number | null;
  critical_c: number | null;
  status: "normal" | "warm" | "hot" | "critical" | "unavailable";
}

export interface TemperatureInfo {
  sensors: ThermalSensor[];
  max_temp_c: number | null;
  overheating_risk: "none" | "elevated" | "high" | "unknown";
  metadata: InspectionMetadata;
}

export interface BatteryInfo {
  present: boolean | null;
  name: string | null;
  manufacturer: string | null;
  model_name: string | null;
  status: string | null;
  charge_percent: number | null;
  plugged_in: boolean | null;
  design_capacity_wh: number | null;
  full_charge_capacity_wh: number | null;
  health_percent: number | null;
  cycle_count: number | null;
  time_remaining_minutes: number | null;
  metadata: InspectionMetadata;
}

export interface OSInfo {
  os_family: string | null;
  distribution: string | null;
  distribution_version: string | null;
  kernel_release: string | null;
  kernel_version: string | null;
  architecture: string | null;
  python_version: string | null;
  is_linux: boolean;
  metadata: InspectionMetadata;
}

export interface CapabilityReport {
  os_platform: string;
  is_linux: boolean;
  distribution: string | null;
  kernel_release: string | null;
  architecture: string;
  proc_accessible: boolean;
  sys_accessible: boolean;
  dmi_sysfs_accessible: boolean;
  is_root: boolean;
  sudo_dmidecode_allowed: boolean;
  available_tools: Record<string, string | null>;
  missing_tools: string[];
  notes: string[];
}

export interface HardwareSummary {
  os: OSInfo;
  system: SystemInfo;
  cpu: CPUInfo;
  memory: MemoryInfo;
  memory_slots: MemorySlotsInfo;
  storage: StorageInfo;
  gpu: GPUInfo;
  motherboard: MotherboardInfo;
  bios: BIOSInfo;
  network: NetworkHardwareInfo;
  temperature: TemperatureInfo;
  battery: BatteryInfo;
  capabilities: CapabilityReport;
  generated_at: string;
}

export interface LiveTelemetry {
  timestamp: string;
  cpu_utilization_percent: number;
  cpu_per_core: number[];
  cpu_frequency_mhz: number | null;
  memory_utilization_percent: number;
  memory_used_gb: number;
  memory_available_gb: number;
  max_temp_c: number | null;
  overheating_risk: string;
  battery_percent: number | null;
  battery_plugged_in: boolean | null;
  uptime_seconds: number;
}

export interface ToolTraceStep {
  stage: "understanding" | "selecting_tool" | "inspecting" | "parsing" | "validating" | "generating" | "rejected";
  label: string;
  tool_name: string | null;
  status: "completed" | "partial" | "failed" | "blocked";
  duration_ms: number | null;
  detail: string | null;
  source: string | null;
  parsed_data: Record<string, unknown> | null;
}

export interface ChatResponse {
  conversation_id: string;
  message_id: string;
  answer: string;
  ai_mode: "local" | "cloud" | "deterministic";
  model_used: string;
  data_transmitted_externally: boolean;
  tool_traces: ToolTraceStep[];
  tools_invoked: string[];
  sources_used: string[];
  follow_up_suggestions: string[];
  warnings: string[];
  created_at: string;
}

export interface MessageRecord {
  id: string;
  conversation_id: string;
  role: "user" | "assistant" | "system";
  content: string;
  ai_mode: string | null;
  model_used: string | null;
  tool_traces: ToolTraceStep[];
  sources_used: string[];
  follow_up_suggestions: string[];
  created_at: string;
}

export interface ConversationSummary {
  id: string;
  title: string;
  ai_mode: string;
  message_count: number;
  cached_categories: string[];
  created_at: string;
  updated_at: string;
}

export interface ConversationDetail {
  id: string;
  title: string;
  ai_mode: string;
  cached_categories: string[];
  last_inspection_at: string | null;
  messages: MessageRecord[];
  created_at: string;
  updated_at: string;
}

export interface ToolSpec {
  name: string;
  description: string;
  category: string;
  permission_level: "unprivileged" | "optional_sudo" | "mixed";
  executable: string | null;
  fixed_args: string[];
  timeout_sec: number;
  execution_policy: string;
  parameters_schema: Record<string, unknown>;
  available_on_host: boolean;
  availability_note: string | null;
}

export interface ToolResult {
  tool_name: string;
  status: "success" | "partial" | "permission_denied" | "unavailable" | "rejected" | "error";
  data: Record<string, unknown>;
  source: string | null;
  duration_ms: number;
  warnings: string[];
  error_message: string | null;
  executed_at: string;
}

export interface ToolExecutionLog {
  id: number;
  conversation_id: string | null;
  tool_name: string;
  arguments: Record<string, unknown>;
  command_executed: string | null;
  status: string;
  duration_ms: number;
  source: string | null;
  error_message: string | null;
  executed_at: string;
}

export interface InspectionHistoryRecord {
  id: number;
  category: string;
  status: string;
  summary_text: string | null;
  duration_ms: number;
  created_at: string;
}

export interface UpgradeRecommendation {
  category: "memory" | "storage" | "gpu" | "thermal" | "general";
  title: string;
  current_configuration: string;
  potential_upgrade: string;
  supporting_evidence: string[];
  compatibility_confidence: "high" | "moderate" | "low" | "unknown";
  missing_information: string[];
  limitations: string[];
}

export interface WorkloadAssessment {
  workload: string;
  suitability: "suitable" | "limited" | "not_recommended" | "insufficient_data";
  summary: string;
  evidence: string[];
  bottlenecks: string[];
  missing_data: string[];
}

export interface HardwareAdvisorReport {
  generated_at: string;
  primary_bottleneck: string;
  bottleneck_evidence: string[];
  upgrades: UpgradeRecommendation[];
  workloads: WorkloadAssessment[];
  disclaimer: string;
}

export interface PrivacySettingsPublic {
  ai_mode: "local" | "cloud" | "deterministic";
  ollama_base_url: string;
  ollama_model: string;
  ollama_reachable: boolean;
  ollama_models: string[];
  cloud_consent_granted: boolean;
  cloud_provider: string;
  cloud_base_url: string;
  cloud_api_key_configured: boolean;
  cloud_model: string;
  privacy_redact_serials: boolean;
  external_transmission_active: boolean;
}

export interface DiagnosticReport {
  generated_at: string;
  app_version: string;
  health_status: "healthy" | "degraded";
  privacy_mode: PrivacySettingsPublic;
  capabilities: CapabilityReport;
  recent_tool_executions: ToolExecutionLog[];
  recent_logs: Array<{ timestamp: string; level: string; logger: string; message: string }>;
  cache_keys: Array<{ key: string; ttl_remaining_sec: number }>;
  database_stats: Record<string, number>;
}
