import React, { useCallback, useState } from 'react';
import {
  ActivityIndicator,
  Alert,
  RefreshControl,
  SafeAreaView,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  TouchableOpacity,
  View,
} from 'react-native';
import { useFocusEffect } from '@react-navigation/native';
import * as ImagePicker from 'expo-image-picker';
import { api } from '../services/api';
import {
  ALLOWED_EVIDENCE_EXTENSIONS,
  MAX_DESCRIPTION_LENGTH,
  MAX_EVIDENCE_SIZE_BYTES,
  REPORT_TYPES,
} from '../constants/choices';
import { COLORS, SHADOW } from '../constants/theme';
import {
  getCurrentTimeString,
  getTodayDateString,
  validateDateString,
  validateTimeString,
} from '../utils/validation';

export default function ReportsScreen() {
  const [reports, setReports] = useState([]);
  const [reportTypes, setReportTypes] = useState(REPORT_TYPES);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');

  const [reportType, setReportType] = useState('harassment');
  const [location, setLocation] = useState('');
  const [incidentDate, setIncidentDate] = useState(getTodayDateString());
  const [incidentTime, setIncidentTime] = useState(getCurrentTimeString());
  const [description, setDescription] = useState('');
  const [evidence, setEvidence] = useState(null);

  const loadReports = useCallback(async (isRefresh = false) => {
    if (isRefresh) setRefreshing(true);
    else setLoading(true);
    setError('');
    try {
      const data = await api.listReports();
      setReports(data.reports || []);
      if (Array.isArray(data.report_types) && data.report_types.length > 0) {
        setReportTypes(data.report_types);
      }
    } catch (err) {
      setError(err.message || 'Unable to load reports.');
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  useFocusEffect(
    useCallback(() => {
      loadReports(false);
    }, [loadReports])
  );

  async function handlePickEvidence() {
    try {
      const perm = await ImagePicker.requestMediaLibraryPermissionsAsync();
      if (perm.status !== 'granted') {
        Alert.alert(
          'Permission Needed',
          'Allow photo library access to attach an image as evidence.'
        );
        return;
      }

      const result = await ImagePicker.launchImageLibraryAsync({
        mediaTypes: ImagePicker.MediaTypeOptions.Images,
        quality: 0.8,
        allowsEditing: false,
      });

      if (result.canceled || !result.assets || result.assets.length === 0) return;

      const asset = result.assets[0];
      const fileName = asset.fileName || asset.uri.split('/').pop() || 'evidence.jpg';
      const lower = fileName.toLowerCase();
      const dot = lower.lastIndexOf('.');
      const ext = dot >= 0 ? lower.slice(dot) : '.jpg';

      if (!ALLOWED_EVIDENCE_EXTENSIONS.includes(ext)) {
        Alert.alert('Unsupported File', `Allowed file types: ${ALLOWED_EVIDENCE_EXTENSIONS.join(', ')}`);
        return;
      }

      if (asset.fileSize && asset.fileSize > MAX_EVIDENCE_SIZE_BYTES) {
        Alert.alert('File Too Large', 'Evidence image must be 5 MB or smaller.');
        return;
      }

      setEvidence({
        uri: asset.uri,
        name: fileName,
        type: asset.mimeType || 'image/jpeg',
        size: asset.fileSize || null,
      });
    } catch {
      Alert.alert('Selection Failed', 'Could not open image picker.');
    }
  }

  async function handleSubmit() {
    setError('');
    const locClean = location.trim();
    const descClean = description.trim();

    if (!reportType) {
      setError('Select a report type.');
      return;
    }
    if (!locClean) {
      setError('Incident location is required.');
      return;
    }
    const dateErr = validateDateString(incidentDate);
    if (dateErr) {
      setError(dateErr);
      return;
    }
    const timeErr = validateTimeString(incidentTime);
    if (timeErr) {
      setError(timeErr);
      return;
    }
    if (descClean.length < 10) {
      setError('Please enter a description of at least 10 characters.');
      return;
    }

    setSubmitting(true);
    try {
      const formData = new FormData();
      formData.append('report_type', reportType);
      formData.append('location', locClean);
      formData.append('incident_date', incidentDate.trim());
      formData.append('incident_time', incidentTime.trim());
      formData.append('description', descClean);

      if (evidence) {
        formData.append('evidence', {
          uri: evidence.uri,
          name: evidence.name,
          type: evidence.type,
        });
      }

      await api.submitReport(formData);
      Alert.alert('Report Submitted', 'Your safety report has been saved securely to your account.');
      setLocation('');
      setDescription('');
      setEvidence(null);
      setIncidentDate(getTodayDateString());
      setIncidentTime(getCurrentTimeString());
      loadReports(true);
    } catch (err) {
      setError(err.message || 'Could not submit report.');
    } finally {
      setSubmitting(false);
    }
  }

  function confirmDelete(report) {
    Alert.alert('Delete Report', `Delete report #${report.id}?`, [
      { text: 'Cancel', style: 'cancel' },
      {
        text: 'Delete',
        style: 'destructive',
        onPress: async () => {
          try {
            await api.deleteReport(report.id);
            loadReports(true);
          } catch (err) {
            Alert.alert('Error', err.message || 'Could not delete report.');
          }
        },
      },
    ]);
  }

  return (
    <SafeAreaView style={styles.safe}>
      <ScrollView
        contentContainerStyle={styles.container}
        refreshControl={
          <RefreshControl refreshing={refreshing} onRefresh={() => loadReports(true)} tintColor={COLORS.primary} />
        }
      >
        <Text style={styles.title}>Incident Reports</Text>
        <Text style={styles.sub}>
          Privately log safety concerns and optional image evidence (max 5 MB).
        </Text>

        {error ? (
          <View style={styles.errorBox}>
            <Text style={styles.errorText}>{error}</Text>
          </View>
        ) : null}

        <View style={[styles.card, SHADOW]}>
          <Text style={styles.cardTitle}>Submit a Safety Report</Text>

          <Text style={styles.label}>Report Type</Text>
          <View style={styles.chipRow}>
            {reportTypes.map((rt) => (
              <TouchableOpacity
                key={rt.value}
                style={[styles.chip, reportType === rt.value && styles.chipActive]}
                onPress={() => setReportType(rt.value)}
              >
                <Text style={[styles.chipText, reportType === rt.value && styles.chipTextActive]}>
                  {rt.label}
                </Text>
              </TouchableOpacity>
            ))}
          </View>

          <Text style={styles.label}>Location</Text>
          <TextInput
            style={styles.input}
            placeholder="Street, landmark, or area"
            placeholderTextColor={COLORS.textLight}
            value={location}
            onChangeText={setLocation}
            maxLength={255}
          />

          <View style={styles.row}>
            <View style={{ flex: 1 }}>
              <Text style={styles.label}>Date (YYYY-MM-DD)</Text>
              <TextInput
                style={styles.input}
                placeholder="2026-12-21"
                placeholderTextColor={COLORS.textLight}
                value={incidentDate}
                onChangeText={setIncidentDate}
              />
            </View>
            <View style={{ flex: 1 }}>
              <Text style={styles.label}>Time (HH:MM)</Text>
              <TextInput
                style={styles.input}
                placeholder="18:30"
                placeholderTextColor={COLORS.textLight}
                value={incidentTime}
                onChangeText={setIncidentTime}
              />
            </View>
          </View>

          <Text style={styles.label}>
            Description ({description.length}/{MAX_DESCRIPTION_LENGTH})
          </Text>
          <TextInput
            style={[styles.input, { height: 96, textAlignVertical: 'top' }]}
            placeholder="Describe what happened (at least 10 characters)..."
            placeholderTextColor={COLORS.textLight}
            multiline
            maxLength={MAX_DESCRIPTION_LENGTH}
            value={description}
            onChangeText={setDescription}
          />

          <TouchableOpacity style={styles.uploadBtn} onPress={handlePickEvidence}>
            <Text style={styles.uploadBtnText}>
              {evidence ? `Attached: ${evidence.name}` : 'Attach Photo Evidence (Optional)'}
            </Text>
          </TouchableOpacity>
          {evidence ? (
            <TouchableOpacity onPress={() => setEvidence(null)} style={{ marginBottom: 12 }}>
              <Text style={{ color: COLORS.danger, fontSize: 12, fontWeight: '700' }}>
                Remove attachment
              </Text>
            </TouchableOpacity>
          ) : null}

          <TouchableOpacity
            style={[styles.primaryBtn, submitting && { opacity: 0.7 }]}
            onPress={handleSubmit}
            disabled={submitting}
          >
            {submitting ? (
              <ActivityIndicator color={COLORS.white} />
            ) : (
              <Text style={styles.primaryBtnText}>Submit Safety Report</Text>
            )}
          </TouchableOpacity>
        </View>

        <Text style={styles.sectionTitle}>My Submitted Reports ({reports.length})</Text>
        {loading && reports.length === 0 ? (
          <ActivityIndicator style={{ marginTop: 16 }} color={COLORS.primary} />
        ) : reports.length === 0 ? (
          <Text style={styles.emptyText}>No reports submitted yet.</Text>
        ) : (
          reports.map((report) => (
            <View key={report.id} style={[styles.reportCard, SHADOW]}>
              <View style={styles.reportHeader}>
                <Text style={styles.reportTitle}>
                  #{report.id} • {report.report_type_label}
                </Text>
                <Text style={styles.statusPill}>{report.status_label}</Text>
              </View>
              <Text style={styles.reportMeta}>
                {report.location} • {report.incident_date} {report.incident_time}
              </Text>
              <Text style={styles.reportDesc}>{report.description}</Text>
              <View style={styles.reportFooter}>
                <Text style={styles.evidenceText}>
                  {report.has_evidence ? `📎 ${report.evidence_name}` : 'No attachment'}
                </Text>
                <TouchableOpacity onPress={() => confirmDelete(report)}>
                  <Text style={styles.deleteLink}>Delete</Text>
                </TouchableOpacity>
              </View>
            </View>
          ))
        )}
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: COLORS.bg },
  container: { padding: 16, paddingBottom: 32 },
  title: { fontSize: 22, fontWeight: '800', color: COLORS.text },
  sub: { fontSize: 13, color: COLORS.textMuted, marginTop: 2, marginBottom: 14 },
  errorBox: {
    backgroundColor: COLORS.dangerLight,
    borderWidth: 1,
    borderColor: COLORS.dangerBorder,
    borderRadius: 10,
    padding: 12,
    marginBottom: 12,
  },
  errorText: { color: COLORS.danger, fontSize: 13, fontWeight: '600' },
  card: {
    backgroundColor: COLORS.surface,
    borderRadius: 18,
    padding: 18,
    borderWidth: 1,
    borderColor: COLORS.border,
    marginBottom: 18,
  },
  cardTitle: { fontSize: 16, fontWeight: '800', color: COLORS.text, marginBottom: 12 },
  label: { fontSize: 13, fontWeight: '700', color: COLORS.text, marginBottom: 6 },
  row: { flexDirection: 'row', gap: 10 },
  chipRow: { flexDirection: 'row', flexWrap: 'wrap', gap: 8, marginBottom: 14 },
  chip: {
    paddingHorizontal: 11,
    paddingVertical: 7,
    borderRadius: 99,
    borderWidth: 1,
    borderColor: COLORS.border,
    backgroundColor: COLORS.bg,
  },
  chipActive: { backgroundColor: COLORS.primary, borderColor: COLORS.primary },
  chipText: { fontSize: 12, fontWeight: '700', color: COLORS.textMuted },
  chipTextActive: { color: COLORS.white },
  input: {
    backgroundColor: COLORS.bg,
    borderWidth: 1,
    borderColor: COLORS.border,
    borderRadius: 12,
    paddingHorizontal: 13,
    paddingVertical: 10,
    fontSize: 14,
    color: COLORS.text,
    marginBottom: 12,
  },
  uploadBtn: {
    borderWidth: 1,
    borderStyle: 'dashed',
    borderColor: COLORS.primaryBorder,
    backgroundColor: COLORS.primaryLight,
    borderRadius: 12,
    paddingVertical: 12,
    paddingHorizontal: 14,
    alignItems: 'center',
    marginBottom: 10,
  },
  uploadBtnText: { color: COLORS.primary, fontWeight: '700', fontSize: 13 },
  primaryBtn: {
    backgroundColor: COLORS.primary,
    borderRadius: 12,
    paddingVertical: 14,
    alignItems: 'center',
    marginTop: 4,
  },
  primaryBtnText: { color: COLORS.white, fontSize: 15, fontWeight: '800' },
  sectionTitle: { fontSize: 16, fontWeight: '800', color: COLORS.text, marginBottom: 10 },
  emptyText: { fontSize: 13, color: COLORS.textMuted },
  reportCard: {
    backgroundColor: COLORS.surface,
    borderRadius: 14,
    padding: 15,
    borderWidth: 1,
    borderColor: COLORS.border,
    marginBottom: 12,
  },
  reportHeader: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: 4 },
  reportTitle: { fontSize: 14, fontWeight: '800', color: COLORS.text },
  statusPill: {
    fontSize: 11,
    fontWeight: '700',
    color: COLORS.primary,
    backgroundColor: COLORS.primaryLight,
    paddingHorizontal: 8,
    paddingVertical: 3,
    borderRadius: 99,
  },
  reportMeta: { fontSize: 12, color: COLORS.textMuted, marginBottom: 6 },
  reportDesc: { fontSize: 13, color: COLORS.text, lineHeight: 19, marginBottom: 8 },
  reportFooter: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' },
  evidenceText: { fontSize: 12, color: COLORS.textMuted },
  deleteLink: { fontSize: 12, fontWeight: '700', color: COLORS.danger },
});
