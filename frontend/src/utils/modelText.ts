import type { Prediction, PredictionExplanation } from '../types'

// Plain wording for what the models return. Anything not listed here (a new
// model or column) is shown under its own name.

type Area = 'traffic' | 'iot' | 'logins' | 'system'
type Contribution = PredictionExplanation['contributions'][number]
type Result = Pick<Prediction, 'model_name' | 'prediction_label' | 'threat_class'>

const areaOf = (modelName: string): Area | null => {
  if (/traffic/i.test(modelName)) return 'traffic'
  if (/iot/i.test(modelName)) return 'iot'
  if (/authorization/i.test(modelName)) return 'logins'
  if (/system log/i.test(modelName)) return 'system'
  return null
}

const areaNames: Record<Area, string> = {
  traffic: 'Network traffic',
  iot: 'IoT devices',
  logins: 'User logins',
  system: 'System logs',
}

export const modelTitle = (modelName: string) => {
  const area = areaOf(modelName)
  return area ? areaNames[area] : modelName
}

export const threatNames = {
  attack: 'Threat',
  suspicious: 'Warning',
  normal: 'Normal',
} as const

const findings: Record<Area, { attack: string; suspicious: string; meaning: string; steps: string[] }> = {
  traffic: {
    attack: 'Highly unusual network connection',
    suspicious: 'Unusual network connection',
    meaning:
      'This connection does not look like the normal traffic the model learned. That can be an attack, or a legitimate service it has not seen before.',
    steps: [
      'Check whether the source and destination are known devices.',
      'Confirm that the service on the destination port should be in use.',
      'Look for more connections from the same source at the same time.',
    ],
  },
  iot: {
    attack: 'Likely attack in IoT traffic',
    suspicious: 'Suspicious IoT traffic',
    meaning:
      'The traffic in this 5-second window resembles the attack traffic the model was trained on.',
    steps: [
      'Find out which device sent the traffic and whether it is working normally.',
      'Check whether a test, scan or update was running at that time.',
      'If nobody can explain it, isolate the device while you investigate.',
    ],
  },
  logins: {
    attack: 'Highly unusual login activity',
    suspicious: 'Unusual login activity',
    meaning:
      'This login differs from the normal logins the model learned. The account may be misused, or the user may simply have done something new.',
    steps: [
      'Ask the account owner whether this was them.',
      'Review the recent failed logins and the computers this account reached.',
      'If the owner does not recognise it, lock the account and reset its password.',
    ],
  },
  system: {
    attack: 'Abnormal system behaviour',
    suspicious: 'Abnormal system behaviour',
    meaning:
      'The pattern of system events is not a normal one. This usually points to a fault, and does not by itself mean an attack.',
    steps: [
      'Open the system log around this time and look for errors.',
      'Check the health and disk space of the server.',
    ],
  },
}

export const resultTitle = (result: Result) => {
  const area = areaOf(result.model_name)

  if (result.threat_class === 'normal') return 'No threat found'
  if (!area || !result.threat_class) return result.prediction_label || 'Not specified'
  return findings[area][result.threat_class]
}

export const resultMeaning = (result: Result) => {
  if (result.threat_class === 'normal') {
    return 'The model did not raise an alert for this record.'
  }

  const area = areaOf(result.model_name)
  return area && result.threat_class ? findings[area].meaning : null
}

export const nextSteps = (result: Result) => {
  const area = areaOf(result.model_name)
  return area && result.threat_class && result.threat_class !== 'normal'
    ? findings[area].steps
    : []
}

const percent = (value: number) => `${Math.round(value * 100)}%`

// Only some models give a probability. The others return a score with no
// upper limit, which must not be shown as a percentage.
export const likelihood = (prediction: Prediction) => {
  const output = prediction.prediction_output

  if (!output || Array.isArray(output)) return null

  for (const kind of ['attack', 'anomaly']) {
    const chance = output[`${kind}_probability`]
    const limit = output[`${kind}_threshold`]

    if (typeof chance === 'number') {
      return {
        chance: percent(chance),
        limit: typeof limit === 'number' ? percent(limit) : null,
      }
    }
  }

  return null
}

const factorNames: Record<Area, Record<string, string>> = {
  traffic: {
    connection_type: 'Type of connection',
    destination_port: 'Destination port',
    data_sent: 'Data sent',
    data_received: 'Data received',
    dns_details: 'DNS request',
    web_details: 'Web request',
    encryption_details: 'Encryption',
    protocol_errors: 'Protocol errors',
    duration: 'Duration',
    missed_bytes: 'Missing data',
  },
  iot: {
    packets: 'Packets',
    bytes: 'Data volume',
    bytes_per_packet: 'Average packet size',
    data_packets: 'Packets carrying data',
    data_packets_per_packet: 'Share of packets carrying data',
    syn: 'New connection requests',
    syn_per_packet: 'Share of new connection requests',
    rst: 'Aborted connections',
    rst_per_packet: 'Share of aborted connections',
    udp: 'UDP packets',
    udp_per_packet: 'Share of UDP packets',
    arp: 'ARP (address lookup) packets',
    arp_per_packet: 'Share of ARP packets',
    icmp: 'Ping (ICMP) packets',
    icmp_per_packet: 'Share of ping packets',
    http: 'Web requests',
    http_bytes: 'Web data',
    modbus: 'Modbus commands',
    'unique_ip.dst_host': 'Different destinations',
    'unique_tcp.srcport': 'Different source ports',
    'unique_tcp.dstport': 'Different destination ports',
  },
  logins: {
    hour: 'Hour of the day',
    failed: 'Login failed',
    new_dst: 'First login to this computer',
    new_src: 'First login from this computer',
    recent_fails: 'Recent failed logins',
    log_gap: 'Time since the previous login',
    duser_diff: 'Used a different account',
    user_events_1h: 'Login events in the last hour',
    user_fail_rate_1h: 'Failed logins in the last hour',
    user_dst_1h: 'Computers reached in the last hour',
    auth: 'Authentication method',
    logon: 'Type of login',
    orient: 'Type of event',
    result: 'Login result',
  },
  // Event names from the public HDFS log templates.
  system: {
    E1: 'Block already existed',
    E2: 'Block verified',
    E3: 'Block read',
    E4: 'Error while reading a block',
    E5: 'Block transfer started',
    E6: 'Block received, with its size',
    E7: 'Error while writing a block',
    E8: 'Write confirmation interrupted',
    E9: 'Block received',
    E10: 'Error confirming a write',
    E11: 'Write confirmation finished',
    E12: 'Error copying a block to its replica',
    E13: 'Empty packet received',
    E14: 'Error while receiving a block',
    E15: 'Position in block file changed',
    E16: 'Block sent',
    E17: 'Block transfer failed',
    E18: 'Block copy started',
    E19: 'Block reopened',
    E20: 'Error while deleting a block',
    E21: 'Block file deleted',
    E22: 'Block allocated',
    E23: 'Block marked for deletion',
    E24: 'Block removed from the copy queue',
    E25: 'Block copy requested',
    E26: 'Block registered',
    E27: 'Block registered twice',
    E28: 'Block belongs to no file',
    E29: 'Block copy timed out',
  },
}

export const factorName = (modelName: string, feature: string) => {
  const area = areaOf(modelName)
  return (area && factorNames[area][feature]) || feature
}

const yesOrNo = new Set(['failed', 'new_dst', 'new_src', 'duser_diff'])

export const factorValue = (modelName: string, { feature, value }: Contribution) => {
  if (typeof value !== 'number') return value

  const area = areaOf(modelName)
  const number = value.toLocaleString(undefined, { maximumFractionDigits: 2 })

  if (area === 'logins') {
    if (yesOrNo.has(feature)) return value ? 'Yes' : 'No'
    if (feature === 'hour') return `${String(value).padStart(2, '0')}:00`
    if (feature === 'user_fail_rate_1h') return percent(value)
    // Stored as a logarithm, so the number means nothing to a reader.
    if (feature === 'log_gap') return null
  }

  if (area === 'iot') {
    if (feature === 'bytes_per_packet') return `${number} bytes`
    if (feature.endsWith('_per_packet')) return percent(value)
    if (feature === 'bytes' || feature === 'http_bytes') return `${number} bytes`
  }

  if (area === 'traffic' && feature === 'duration') return `${number} seconds`
  if (area === 'system') return value === 0 ? 'did not happen' : `${number}×`

  return number
}
