#pragma once
#include <ARQCore/dll.h>

#include <ARQCore/refdata_entities.h>

#include <vector>

namespace ARQ::RD::Meta
{

struct EntityMetadata
{
	std::string_view        name;
	uint32_t                revision;
	std::vector<MemberInfo> membersInfo;
};

// Shorthand functions
ARQCore_API const EntityMetadata&                get( const std::string_view entityName );
ARQCore_API const std::vector<EntityMetadata>&   getAll();
ARQCore_API const std::vector<std::string_view>& getAllNames();
ARQCore_API const std::vector<MemberInfo>&       getHeaderMemberInfos();

class EntityMetadataRegistry
{
public:
	[[nodiscard]] ARQCore_API static const EntityMetadataRegistry& inst();

	ARQCore_API const EntityMetadata& get( const std::string_view entityName ) const;

	[[nodiscard]] ARQCore_API const std::vector<EntityMetadata>&   getAll()      const { return m_metadataList; };
	[[nodiscard]] ARQCore_API const std::vector<std::string_view>& getAllNames() const { return m_entityNames; }

public:
	template<c_RefData T>
	struct Reg
	{
		Reg()
		{
			std::vector<MemberInfo> membersInfo( std::begin( Traits<T>::membersInfo ), std::end( Traits<T>::membersInfo ) );

			EntityMetadata meta{
				.name        = Traits<T>::name(),
				.revision    = Traits<T>::revision(),
				.membersInfo = std::move( membersInfo )
			};

			EntityMetadataRegistry::instMut().m_metadataList.push_back( std::move( meta ) );
			EntityMetadataRegistry::instMut().m_entityNames.push_back( Traits<T>::name() );
		}
	};

private:
	[[nodiscard]] ARQCore_API static EntityMetadataRegistry& instMut();

private:
	std::vector<EntityMetadata>   m_metadataList;
	std::vector<std::string_view> m_entityNames;
};

}

#define ARQ_REG_RD_ENTITY_META( TYPE ) \
	static ARQ::RD::Meta::EntityMetadataRegistry::Reg<TYPE> rdEntityMeta_##TYPE; \

