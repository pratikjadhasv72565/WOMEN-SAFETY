import React from 'react';
import {
  Linking,
  SafeAreaView,
  ScrollView,
  StyleSheet,
  Text,
  TouchableOpacity,
  View,
} from 'react-native';
import { HELPLINES } from '../constants/choices';
import { COLORS, SHADOW } from '../constants/theme';

const GUIDES = [
  {
    icon: '🛡️',
    title: 'Personal Safety',
    text: 'Stay aware of your surroundings, plan routes ahead, avoid sharing live routines publicly, and keep trusted contacts accessible.',
  },
  {
    icon: '📱',
    title: 'Digital Safety',
    text: 'Use strong unique passwords, enable two-factor authentication, review app location permissions, and avoid clicking suspicious links.',
  },
  {
    icon: '🚕',
    title: 'Travel Safety',
    text: 'Verify vehicle details before boarding, sit where you can exit easily, start a Safety Check-In, and keep your phone charged.',
  },
  {
    icon: '🏠',
    title: 'Home Safety',
    text: 'Keep emergency numbers handy, lock entryways, and agree on a check-in routine with family or roommates.',
  },
  {
    icon: '🔒',
    title: 'Privacy Awareness',
    text: 'Review social media privacy settings regularly and avoid sharing sensitive personal details or real-time location with strangers.',
  },
];

export default function ResourcesScreen() {
  return (
    <SafeAreaView style={styles.safe}>
      <ScrollView contentContainerStyle={styles.container}>
        <Text style={styles.title}>Safety Guides &amp; Helplines</Text>
        <Text style={styles.sub}>
          Practical awareness tips and direct access to official emergency numbers.
        </Text>

        <Text style={styles.sectionTitle}>Direct Emergency Helplines</Text>
        {HELPLINES.map((hl) => (
          <TouchableOpacity
            key={hl.number}
            style={[styles.hlRow, SHADOW]}
            onPress={() => Linking.openURL(`tel:${hl.number}`)}
          >
            <View style={[styles.hlBadge, { backgroundColor: hl.color || COLORS.danger }]}>
              <Text style={styles.hlNum}>{hl.number}</Text>
            </View>
            <View style={{ flex: 1 }}>
              <Text style={styles.hlName}>{hl.name}</Text>
              <Text style={styles.hlDesc}>{hl.description}</Text>
            </View>
            <Text style={styles.callTag}>Call</Text>
          </TouchableOpacity>
        ))}

        <Text style={[styles.sectionTitle, { marginTop: 18 }]}>Safety Library</Text>
        {GUIDES.map((g) => (
          <View key={g.title} style={[styles.guideCard, SHADOW]}>
            <Text style={styles.guideTitle}>
              {g.icon}  {g.title}
            </Text>
            <Text style={styles.guideText}>{g.text}</Text>
          </View>
        ))}
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: COLORS.bg },
  container: { padding: 16, paddingBottom: 32 },
  title: { fontSize: 22, fontWeight: '800', color: COLORS.text },
  sub: { fontSize: 13, color: COLORS.textMuted, marginTop: 2, marginBottom: 16 },
  sectionTitle: { fontSize: 16, fontWeight: '800', color: COLORS.text, marginBottom: 10 },
  hlRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 12,
    backgroundColor: COLORS.surface,
    borderRadius: 14,
    padding: 12,
    borderWidth: 1,
    borderColor: COLORS.border,
    marginBottom: 10,
  },
  hlBadge: {
    minWidth: 58,
    paddingHorizontal: 10,
    paddingVertical: 10,
    borderRadius: 12,
    alignItems: 'center',
  },
  hlNum: { color: COLORS.white, fontSize: 17, fontWeight: '900' },
  hlName: { fontSize: 14, fontWeight: '800', color: COLORS.text },
  hlDesc: { fontSize: 12, color: COLORS.textMuted, marginTop: 2 },
  callTag: { fontSize: 13, fontWeight: '800', color: COLORS.primary, paddingHorizontal: 8 },
  guideCard: {
    backgroundColor: COLORS.surface,
    borderRadius: 14,
    padding: 15,
    borderWidth: 1,
    borderColor: COLORS.border,
    marginBottom: 10,
  },
  guideTitle: { fontSize: 15, fontWeight: '800', color: COLORS.text, marginBottom: 6 },
  guideText: { fontSize: 13, color: COLORS.textMuted, lineHeight: 19 },
});
