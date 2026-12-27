import React, { useCallback, useState } from 'react';
import {
  ActivityIndicator,
  Alert,
  Linking,
  Modal,
  RefreshControl,
  SafeAreaView,
  ScrollView,
  StyleSheet,
  Switch,
  Text,
  TextInput,
  TouchableOpacity,
  View,
} from 'react-native';
import { useFocusEffect } from '@react-navigation/native';
import { api } from '../services/api';
import { RELATIONSHIP_CHOICES } from '../constants/choices';
import { COLORS, SHADOW } from '../constants/theme';
import { normalizePhone, validatePhone } from '../utils/validation';

export default function ContactsScreen() {
  const [contacts, setContacts] = useState([]);
  const [relationships, setRelationships] = useState(RELATIONSHIP_CHOICES);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState('');

  const [modalVisible, setModalVisible] = useState(false);
  const [editingContact, setEditingContact] = useState(null);
  const [name, setName] = useState('');
  const [phone, setPhone] = useState('');
  const [relationship, setRelationship] = useState('parent');
  const [isPrimary, setIsPrimary] = useState(false);
  const [formError, setFormError] = useState('');
  const [saving, setSaving] = useState(false);

  const loadContacts = useCallback(async (isRefresh = false) => {
    if (isRefresh) setRefreshing(true);
    else setLoading(true);
    setError('');
    try {
      const data = await api.listContacts();
      setContacts(data.contacts || []);
      if (Array.isArray(data.relationship_choices) && data.relationship_choices.length > 0) {
        setRelationships(data.relationship_choices);
      }
    } catch (err) {
      setError(err.message || 'Unable to load contacts.');
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  useFocusEffect(
    useCallback(() => {
      loadContacts(false);
    }, [loadContacts])
  );

  function openAddModal() {
    setEditingContact(null);
    setName('');
    setPhone('');
    setRelationship(relationships[0]?.value || 'parent');
    setIsPrimary(contacts.length === 0);
    setFormError('');
    setModalVisible(true);
  }

  function openEditModal(contact) {
    setEditingContact(contact);
    setName(contact.name);
    setPhone(contact.phone);
    setRelationship(contact.relationship);
    setIsPrimary(Boolean(contact.is_primary));
    setFormError('');
    setModalVisible(true);
  }

  async function handleSave() {
    setFormError('');
    const cleanName = name.trim();
    if (!cleanName) {
      setFormError('Contact name is required.');
      return;
    }
    const phoneErr = validatePhone(phone);
    if (phoneErr) {
      setFormError(phoneErr);
      return;
    }

    setSaving(true);
    try {
      const payload = {
        name: cleanName,
        phone: normalizePhone(phone),
        relationship,
        is_primary: isPrimary,
      };
      if (editingContact) {
        await api.updateContact(editingContact.id, payload);
      } else {
        await api.addContact(payload);
      }
      setModalVisible(false);
      loadContacts(true);
    } catch (err) {
      setFormError(err.message || 'Could not save contact.');
    } finally {
      setSaving(false);
    }
  }

  async function handleSetPrimary(contact) {
    try {
      await api.setPrimaryContact(contact.id);
      loadContacts(true);
    } catch (err) {
      Alert.alert('Error', err.message || 'Could not update primary contact.');
    }
  }

  function confirmDelete(contact) {
    Alert.alert(
      'Delete Contact',
      `Remove ${contact.name} from your trusted contacts?`,
      [
        { text: 'Cancel', style: 'cancel' },
        {
          text: 'Delete',
          style: 'destructive',
          onPress: async () => {
            try {
              await api.deleteContact(contact.id);
              loadContacts(true);
            } catch (err) {
              Alert.alert('Error', err.message || 'Could not delete contact.');
            }
          },
        },
      ]
    );
  }

  return (
    <SafeAreaView style={styles.safe}>
      <ScrollView
        contentContainerStyle={styles.container}
        refreshControl={
          <RefreshControl refreshing={refreshing} onRefresh={() => loadContacts(true)} tintColor={COLORS.primary} />
        }
      >
        <View style={styles.header}>
          <View>
            <Text style={styles.title}>Trusted Guardians</Text>
            <Text style={styles.sub}>{contacts.length} contact(s) in your safety circle</Text>
          </View>
          <TouchableOpacity style={styles.addBtn} onPress={openAddModal}>
            <Text style={styles.addBtnText}>+ Add</Text>
          </TouchableOpacity>
        </View>

        {error ? (
          <View style={styles.errorBox}>
            <Text style={styles.errorText}>{error}</Text>
          </View>
        ) : null}

        {loading ? (
          <ActivityIndicator style={{ marginTop: 32 }} color={COLORS.primary} />
        ) : contacts.length === 0 ? (
          <View style={[styles.emptyCard, SHADOW]}>
            <Text style={{ fontSize: 40, marginBottom: 10 }}>👥</Text>
            <Text style={styles.emptyTitle}>No trusted contacts yet</Text>
            <Text style={styles.emptySub}>
              Add family members or friends so you can call or draft emergency SMS alerts quickly.
            </Text>
            <TouchableOpacity style={styles.emptyBtn} onPress={openAddModal}>
              <Text style={styles.addBtnText}>Add Your First Contact</Text>
            </TouchableOpacity>
          </View>
        ) : (
          contacts.map((contact) => (
            <View
              key={contact.id}
              style={[styles.card, SHADOW, contact.is_primary && styles.primaryCard]}
            >
              <View style={styles.cardTop}>
                <View style={styles.avatar}>
                  <Text style={styles.avatarText}>{(contact.name || '?')[0].toUpperCase()}</Text>
                </View>
                <View style={{ flex: 1 }}>
                  <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
                    <Text style={styles.contactName}>{contact.name}</Text>
                    {contact.is_primary ? (
                      <View style={styles.primaryBadge}>
                        <Text style={styles.primaryBadgeText}>PRIMARY</Text>
                      </View>
                    ) : null}
                  </View>
                  <Text style={styles.contactRel}>{contact.relationship_label}</Text>
                  <Text style={styles.contactPhone}>{contact.phone}</Text>
                </View>
              </View>

              <View style={styles.actionsRow}>
                <TouchableOpacity
                  style={styles.smallBtn}
                  onPress={() => Linking.openURL(`tel:${normalizePhone(contact.phone)}`)}
                >
                  <Text style={styles.smallBtnText}>Call</Text>
                </TouchableOpacity>
                {!contact.is_primary ? (
                  <TouchableOpacity
                    style={[styles.smallBtn, { backgroundColor: COLORS.warningLight }]}
                    onPress={() => handleSetPrimary(contact)}
                  >
                    <Text style={[styles.smallBtnText, { color: COLORS.warning }]}>Set Primary</Text>
                  </TouchableOpacity>
                ) : null}
                <TouchableOpacity
                  style={[styles.smallBtn, { backgroundColor: COLORS.primaryLight }]}
                  onPress={() => openEditModal(contact)}
                >
                  <Text style={[styles.smallBtnText, { color: COLORS.primary }]}>Edit</Text>
                </TouchableOpacity>
                <TouchableOpacity
                  style={[styles.smallBtn, { backgroundColor: COLORS.dangerLight }]}
                  onPress={() => confirmDelete(contact)}
                >
                  <Text style={[styles.smallBtnText, { color: COLORS.danger }]}>Delete</Text>
                </TouchableOpacity>
              </View>
            </View>
          ))
        )}
      </ScrollView>

      <Modal visible={modalVisible} animationType="slide" transparent onRequestClose={() => setModalVisible(false)}>
        <View style={styles.modalOverlay}>
          <View style={styles.modalCard}>
            <Text style={styles.modalTitle}>
              {editingContact ? 'Edit Trusted Contact' : 'Add Trusted Contact'}
            </Text>

            {formError ? (
              <View style={styles.errorBox}>
                <Text style={styles.errorText}>{formError}</Text>
              </View>
            ) : null}

            <Text style={styles.label}>Full Name</Text>
            <TextInput
              style={styles.input}
              placeholder="Contact full name"
              placeholderTextColor={COLORS.textLight}
              value={name}
              onChangeText={setName}
            />

            <Text style={styles.label}>Phone Number</Text>
            <TextInput
              style={styles.input}
              placeholder="10-15 digit phone number"
              placeholderTextColor={COLORS.textLight}
              keyboardType="phone-pad"
              value={phone}
              onChangeText={setPhone}
            />

            <Text style={styles.label}>Relationship</Text>
            <View style={styles.chipRow}>
              {relationships.map((item) => (
                <TouchableOpacity
                  key={item.value}
                  style={[styles.chip, relationship === item.value && styles.chipActive]}
                  onPress={() => setRelationship(item.value)}
                >
                  <Text style={[styles.chipText, relationship === item.value && styles.chipTextActive]}>
                    {item.label}
                  </Text>
                </TouchableOpacity>
              ))}
            </View>

            <View style={styles.switchRow}>
              <Text style={styles.label}>Set as Primary Contact</Text>
              <Switch
                value={isPrimary}
                onValueChange={setIsPrimary}
                trackColor={{ true: COLORS.primary, false: '#d1d5db' }}
              />
            </View>

            <View style={styles.modalBtns}>
              <TouchableOpacity
                style={[styles.modalBtn, { backgroundColor: COLORS.surfaceMuted }]}
                onPress={() => setModalVisible(false)}
              >
                <Text style={{ fontWeight: '700', color: COLORS.textMuted }}>Cancel</Text>
              </TouchableOpacity>
              <TouchableOpacity
                style={[styles.modalBtn, { backgroundColor: COLORS.primary }]}
                onPress={handleSave}
                disabled={saving}
              >
                {saving ? (
                  <ActivityIndicator color={COLORS.white} />
                ) : (
                  <Text style={{ fontWeight: '800', color: COLORS.white }}>Save</Text>
                )}
              </TouchableOpacity>
            </View>
          </View>
        </View>
      </Modal>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: COLORS.bg },
  container: { padding: 16, paddingBottom: 32 },
  header: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: 16 },
  title: { fontSize: 22, fontWeight: '800', color: COLORS.text },
  sub: { fontSize: 13, color: COLORS.textMuted, marginTop: 2 },
  addBtn: { backgroundColor: COLORS.primary, paddingHorizontal: 16, paddingVertical: 10, borderRadius: 12 },
  addBtnText: { color: COLORS.white, fontWeight: '800', fontSize: 14 },
  errorBox: {
    backgroundColor: COLORS.dangerLight,
    borderWidth: 1,
    borderColor: COLORS.dangerBorder,
    borderRadius: 10,
    padding: 12,
    marginBottom: 12,
  },
  errorText: { color: COLORS.danger, fontSize: 13, fontWeight: '600' },
  emptyCard: {
    backgroundColor: COLORS.surface,
    borderRadius: 20,
    padding: 28,
    alignItems: 'center',
    borderWidth: 1,
    borderColor: COLORS.border,
  },
  emptyTitle: { fontSize: 18, fontWeight: '800', color: COLORS.text },
  emptySub: { fontSize: 13, color: COLORS.textMuted, textAlign: 'center', marginTop: 6, marginBottom: 18 },
  emptyBtn: { backgroundColor: COLORS.primary, paddingHorizontal: 20, paddingVertical: 12, borderRadius: 12 },
  card: {
    backgroundColor: COLORS.surface,
    borderRadius: 16,
    padding: 16,
    borderWidth: 1,
    borderColor: COLORS.border,
    marginBottom: 12,
  },
  primaryCard: { borderColor: COLORS.primaryBorder, borderWidth: 1.5 },
  cardTop: { flexDirection: 'row', alignItems: 'center', gap: 12 },
  avatar: {
    width: 46,
    height: 46,
    borderRadius: 23,
    backgroundColor: COLORS.primaryLight,
    justifyContent: 'center',
    alignItems: 'center',
  },
  avatarText: { fontSize: 20, fontWeight: '800', color: COLORS.primary },
  contactName: { fontSize: 16, fontWeight: '800', color: COLORS.text },
  primaryBadge: { backgroundColor: COLORS.primaryLight, paddingHorizontal: 8, paddingVertical: 2, borderRadius: 99 },
  primaryBadgeText: { fontSize: 10, fontWeight: '800', color: COLORS.primary },
  contactRel: { fontSize: 12, color: COLORS.textMuted, marginTop: 2 },
  contactPhone: { fontSize: 14, color: COLORS.text, fontWeight: '600', marginTop: 2 },
  actionsRow: { flexDirection: 'row', flexWrap: 'wrap', gap: 8, marginTop: 14 },
  smallBtn: { backgroundColor: COLORS.surfaceMuted, paddingHorizontal: 12, paddingVertical: 8, borderRadius: 8 },
  smallBtnText: { fontSize: 12, fontWeight: '700', color: COLORS.text },
  modalOverlay: { flex: 1, backgroundColor: 'rgba(17,12,28,0.5)', justifyContent: 'flex-end' },
  modalCard: {
    backgroundColor: COLORS.surface,
    borderTopLeftRadius: 24,
    borderTopRightRadius: 24,
    padding: 22,
  },
  modalTitle: { fontSize: 20, fontWeight: '800', color: COLORS.text, marginBottom: 14 },
  label: { fontSize: 13, fontWeight: '700', color: COLORS.text, marginBottom: 6 },
  input: {
    backgroundColor: COLORS.bg,
    borderWidth: 1,
    borderColor: COLORS.border,
    borderRadius: 12,
    paddingHorizontal: 14,
    paddingVertical: 11,
    fontSize: 15,
    color: COLORS.text,
    marginBottom: 12,
  },
  chipRow: { flexDirection: 'row', flexWrap: 'wrap', gap: 8, marginBottom: 14 },
  chip: {
    paddingHorizontal: 12,
    paddingVertical: 7,
    borderRadius: 99,
    borderWidth: 1,
    borderColor: COLORS.border,
    backgroundColor: COLORS.bg,
  },
  chipActive: { backgroundColor: COLORS.primary, borderColor: COLORS.primary },
  chipText: { fontSize: 12, fontWeight: '700', color: COLORS.textMuted },
  chipTextActive: { color: COLORS.white },
  switchRow: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: 18 },
  modalBtns: { flexDirection: 'row', gap: 10 },
  modalBtn: { flex: 1, paddingVertical: 13, borderRadius: 12, alignItems: 'center' },
});
